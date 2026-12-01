import csv
import io
from datetime import date, datetime, timedelta, timezone

import pytest

from app.ingest import (IngestError, detect_date_order, ingest_csv, load_constants, load_questions, norm_title,
                        parse_lat_lon, parse_timestamp)
from conftest import user_headers


def export(form: str, rows: list[dict], drop: tuple = ()) -> str:
    """CSV shaped like a Google Forms export: 'Timestamp' + the full question titles as headers."""
    questions = [q for q in load_questions(form) if q.field not in drop]
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["Timestamp"] + [q.title for q in questions])
    for r in rows:
        w.writerow([r.get("Timestamp", "")] + [r.get(q.field, "") for q in questions])
    return out.getvalue()


def registration(mobile="9876543210", ts="2026/12/01 6:30:00 PM GMT+5:30", **extra) -> dict:
    return {"Timestamp": ts, "farmer_name": "Ramesh Patil", "mobile_number": mobile, "district": "Nashik",
            "village": "Niphad", "taluka": "Niphad",
            "languages": "मराठी, हिंदी", "farm_area": "2.5", "crop_variety": "सोनाका (Sonaka)",
            "gps_location": "https://www.google.com/maps/@19.9975,73.7898,15z", "consent": "Yes / होय",
            **extra}


def weekly(mobile="9876543210", ts="2026/12/08 7:00:00 AM GMT+5:30", **extra) -> dict:
    return {"Timestamp": ts, "farmer_name": "Ramesh Patil", "mobile_number": mobile,
            "observation_date": "2026-12-07", "last_pruning_date": "2026-10-05",
            "last_pruning_type": "फळ छाटणी (Forward / fruit pruning)", "crop_stage": "मणी वाढ (Berry set & development)",
            "disease_found": "Yes / होय", "disease_name": "भुरी (Powdery Mildew)", "pest_found": "No / नाही",
            "weekly_consent": "Yes / होय", **extra}


def run(client, form, text, **kw):
    db = client.app.state.db
    return ingest_csv(db.engine, db.tables, form, text, **kw)


# ------------------------------------------------------------ codebook

def test_every_form_field_is_a_column(app):
    tables = app.state.db.tables
    targets = {"registration": ("farmers", "farms"), "weekly": ("weekly_observations",)}
    for form, names in targets.items():
        questions = load_questions(form)
        assert len({norm_title(q.title) for q in questions}) == len(questions), "duplicate titles"
        for q in questions:
            assert sum(q.field in tables[n].c for n in names) == 1, f"{form}.{q.field}"
    assert "mobile_number" in [q.field for q in load_questions("weekly")]


def test_no_option_contains_the_checkbox_separator():
    """Checkbox answers are joined with ';' or ', ', so splitting is only safe while no option has one."""
    lists = dict(load_constants())
    lists |= {f"{form}.{q.field}": q.options for form in ("registration", "weekly") for q in load_questions(form)}
    assert lists["registration.languages"] and lists["weekly.crop_stage"]      # options really are parsed
    for name, options in lists.items():
        assert not [o for o in options if ", " in o or ";" in o], name


# ------------------------------------------------------------ parsing

def test_timestamp_formats():
    ist = timezone(timedelta(hours=5, minutes=30))
    want = datetime(2026, 12, 1, 18, 30, tzinfo=ist)
    assert parse_timestamp("2026/12/01 6:30:00 PM GMT+5:30", "dmy") == want
    assert parse_timestamp("01/12/2026 18:30:00", "dmy") == want
    assert parse_timestamp("12/1/2026 18:30:00", "mdy") == want
    assert parse_timestamp("2026-12-01T13:00:00+00:00", "dmy") == want
    assert parse_timestamp("2026/12/01 12:05:00 AM GMT+5:30", "dmy").hour == 0


def test_date_order_detection():
    assert detect_date_order(["01/12/2026 10:00:00", "25/12/2026 10:00:00"]) == "dmy"
    assert detect_date_order(["12/25/2026"]) == "mdy"
    assert detect_date_order(["01/02/2026", "2026/12/30 1:00:00 PM GMT+5:30"]) is None
    with pytest.raises(IngestError):
        detect_date_order(["25/12/2026", "12/25/2026"])


def test_location_parsing():
    assert parse_lat_lon("19.9975, 73.7898") == (19.9975, 73.7898)
    assert parse_lat_lon("https://maps.google.com/?q=19.9975,73.7898") == (19.9975, 73.7898)
    assert parse_lat_lon("https://maps.app.goo.gl/abc") is None


# ------------------------------------------------------------ registration

def test_registration_creates_farmer_and_farm(client):
    report = run(client, "registration", export("registration", [registration()]))
    assert (report.imported, report.rejected) == (1, [])

    farmer = client.get("/farmers/by-mobile/9876543210").json()
    assert farmer["farmer_id"] == "KMF00001"
    assert farmer["consent"] is True and farmer["village"] == "Niphad"
    assert farmer["languages"] == ["मराठी", "हिंदी"]                      # checkbox → list
    assert farmer["submitted_at"].startswith("2026-12-01T13:00:00")   # stored as UTC
    assert farmer["source_response_id"].startswith("registration:")
    (farm,) = client.get("/farmers/KMF00001/farms").json()
    assert (farm["farm_area"], farm["latitude"], farm["longitude"]) == (2.5, 19.9975, 73.7898)
    assert (farm["main_crop"], farm["crop_variety"]) == ("द्राक्षे (Grapes)", "सोनाका (Sonaka)")   # grapes by default
    assert farm["source_response_id"] == farmer["source_response_id"]


@pytest.mark.parametrize("joined", ["मराठी;English", "मराठी, English"])
def test_checkbox_answers_from_download_or_sheet(client, joined):
    """The Forms "Download responses" CSV joins choices with ';', the linked Sheet with ', '."""
    run(client, "registration", export("registration", [registration(languages=joined)]))
    assert client.get("/farmers").json()[0]["languages"] == ["मराठी", "English"]


def test_reimport_never_duplicates(client):
    text = export("registration", [registration()])
    run(client, "registration", text)
    again = run(client, "registration", text)
    assert (again.imported, again.already_imported) == (0, 1)
    assert len(client.get("/farmers").json()) == 1


def test_bad_rows_are_rejected_and_kept_for_review(client):
    text = export("registration", [
        registration(),
        registration(ts="2026/12/02 9:00:00 AM GMT+5:30", farmer_name="Second try"),   # same mobile
        registration(mobile="9123456780", farm_area="two"),
        registration(mobile="9123456781", district="Atlantis"),
    ])
    report = run(client, "registration", text)
    assert report.imported == 1
    reasons = [r["reason"] for r in report.rejected]
    assert "already registered as KMF00001" in reasons[0]
    assert "farm_area: not a number" in reasons[1]
    assert "ref_districts" in reasons[2]
    rejects = client.get("/ingest/rejects").json()
    assert len(rejects) == 3 and "Second try" in [r["answers"]["farmer_name"] for r in rejects]
    # the failed rows left nothing behind
    assert len(client.get("/farmers").json()) == 1 and len(client.get("/farms").json()) == 1


def test_dry_run_saves_nothing(client):
    report = run(client, "registration", export("registration", [registration()]), dry_run=True)
    assert report.imported == 1 and report.dry_run
    assert client.get("/farmers").json() == []


@pytest.mark.parametrize("line_break", ["\n", " ", ""])
def test_headers_match_however_forms_stored_the_line_break(client, line_break):
    """Titles are 'मराठी\n(English)'; the live form/Sheet may keep the break, use a space or drop it."""
    header, body = export("registration", [registration()]).split("\r\n", 1)
    text = header.replace("\n", line_break) + "\r\n" + body
    assert run(client, "registration", text).imported == 1


def test_wrong_file_is_refused(client):
    with pytest.raises(IngestError, match="not in the registration form"):
        run(client, "registration", export("weekly", [weekly()]))
    with pytest.raises(IngestError, match="Timestamp"):
        run(client, "weekly", "a,b\n1,2\n")


# ------------------------------------------------------------ weekly

def test_weekly_matches_by_mobile_number(client):
    run(client, "registration", export("registration", [registration()]))
    report = run(client, "weekly", export("weekly", [weekly()]))
    assert (report.imported, report.rejected, report.warnings) == (1, [], [])
    (obs,) = client.get("/observations").json()
    assert (obs["farmer_id"], obs["farm_id"]) == ("KMF00001", "KMP00001")
    assert obs["observation_date"] == "2026-12-07" and obs["disease_found"] is True
    assert obs["disease_name"] == "भुरी (Powdery Mildew)" and obs["mobile_number"] == "9876543210"


def test_weekly_pruning_feeds_the_risk_engine(client):
    run(client, "registration", export("registration", [registration()]))
    report = run(client, "weekly", export("weekly", [
        weekly(),
        weekly(ts="2026/12/15 7:00:00 AM GMT+5:30", observation_date="2026-12-14"),       # same pruning again
        weekly(ts="2026/12/22 7:00:00 AM GMT+5:30", last_pruning_date="2027-01-05"),      # in the future
    ]))
    assert report.imported == 3 and len(report.warnings) == 1 and "after the submission date" in report.warnings[0]
    (p,) = client.get("/prunings").json()
    assert (p["farm_id"], p["pruning_date"], p["pruning_type"]) == ("KMP00001", "2026-10-05", "forward")
    assert client.get("/observations").json()[0]["last_pruning_type"].startswith("फळ छाटणी")


def test_weekly_before_registration_is_retried(client):
    text = export("weekly", [weekly()])
    first = run(client, "weekly", text)
    assert first.imported == 0 and "import Registration first" in first.rejected[0]["reason"]
    assert len(client.get("/ingest/rejects?form=weekly").json()) == 1

    run(client, "registration", export("registration", [registration()]))
    second = run(client, "weekly", text)
    assert second.imported == 1
    assert client.get("/ingest/rejects").json() == []


def test_farmer_with_several_farms_is_imported_without_farm(client):
    run(client, "registration", export("registration", [registration()]))
    client.post("/farms", json={"farmer_id": "KMF00001", "farm_name": "Plot B"})
    report = run(client, "weekly", export("weekly", [weekly()]))
    assert report.imported == 1 and "has 2 farms" in report.warnings[0]
    assert client.get("/observations").json()[0]["farm_id"] is None
    assert client.get("/prunings").json() == []          # no farm → pruning can't be placed


def test_ambiguous_dates_warn_and_flag_overrides(client):
    run(client, "registration", export("registration", [registration()]))
    text = export("weekly", [weekly(ts="02/12/2026 07:00:00", observation_date="01/12/2026")])
    report = run(client, "weekly", text, dry_run=True)
    assert report.date_order == "dmy" and "day/month" in report.warnings[0]
    run(client, "weekly", text, date_order="mdy")
    assert client.get("/observations").json()[0]["observation_date"] == str(date(2026, 1, 12))


# ------------------------------------------------------------ API

def test_upload_endpoint_is_admin_only(client):
    files = {"file": ("r.csv", export("registration", [registration()]), "text/csv")}
    staff = user_headers(client, "staff")
    assert client.post("/ingest/registration", files=files, headers=staff).status_code == 403

    r = client.post("/ingest/registration?dry_run=true", files=files)
    assert r.status_code == 200 and r.json()["imported"] == 1 and r.json()["dry_run"] is True
    r = client.post("/ingest/registration", files=files)
    assert r.json()["imported"] == 1
    assert client.post("/ingest/weekly", files=files).status_code == 422          # wrong form
    assert client.post("/ingest/harvest", files=files).status_code == 422         # not supported
