import csv
import io
import json
import re
from datetime import date, datetime, timedelta, timezone

import pytest

from app.config import REPO_ROOT
from app.ingest import (IngestError, as_mobile, detect_date_order, ingest_csv, load_questions,
                        parse_lat_lon, parse_timestamp)
from conftest import user_headers

FORMS_DIR = REPO_ROOT / "google_forms"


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
            "age": "45", "smartphone": "Yes / होय", "internet": "No / नाही",
            "languages": "Marathi, Hindi", "farm_area": "2.5", "main_crop": "द्राक्षे (Grapes)",
            "gps_location": "https://www.google.com/maps/@19.9975,73.7898,15z", "consent": "Yes / होय",
            **extra}


def weekly(mobile="9876543210", ts="2026/12/08 7:00:00 AM GMT+5:30", **extra) -> dict:
    return {"Timestamp": ts, "farmer_id": "don't know", "farmer_name": "Ramesh Patil", "mobile_number": mobile,
            "farm_id": "", "observation_date": "2026-12-07", "pest_found": "No / नाही",
            "fertilizer_type": "Urea, NPK", "crop_age": "60", "weekly_consent": "Yes / होय", **extra}


def run(client, form, text, **kw):
    db = client.app.state.db
    return ingest_csv(db.engine, db.tables, form, text, **kw)


# ------------------------------------------------------------ codebook

def test_every_form_field_is_a_column(app):
    tables = app.state.db.tables
    targets = {"registration": ("farmers", "farms"), "weekly": ("weekly_observations",)}
    for form, names in targets.items():
        questions = load_questions(form)
        assert len({re.sub(r"\s+", " ", q.title) for q in questions}) == len(questions), "duplicate titles"
        for q in questions:
            assert sum(q.field in tables[n].c for n in names) == 1, f"{form}.{q.field}"
    assert "mobile_number" in [q.field for q in load_questions("weekly")]


def test_no_option_contains_the_checkbox_separator():
    """Forms joins checkbox answers with ', ', so splitting is only safe while no option has one."""
    for path in [FORMS_DIR / "constants.js", *(FORMS_DIR / "definitions").glob("*.js")]:
        for array in re.findall(r"\[([^\[\]]*)\]", path.read_text(encoding="utf-8")):
            for literal in re.findall(r'"(?:[^"\\]|\\.)*"', array):
                assert ", " not in json.loads(literal), f"{path.name}: {literal}"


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


def test_mobile_and_location_parsing():
    assert as_mobile("+91 98765-43210") == as_mobile("098765 43210") == "9876543210"
    assert as_mobile("KMF00001") is None and as_mobile("12345") is None
    assert parse_lat_lon("19.9975, 73.7898") == (19.9975, 73.7898)
    assert parse_lat_lon("https://maps.google.com/?q=19.9975,73.7898") == (19.9975, 73.7898)
    assert parse_lat_lon("https://maps.app.goo.gl/abc") is None


# ------------------------------------------------------------ registration

def test_registration_creates_farmer_and_farm(client):
    report = run(client, "registration", export("registration", [registration()]))
    assert (report.imported, report.rejected) == (1, [])

    farmer = client.get("/farmers/by-mobile/9876543210").json()
    assert farmer["farmer_id"] == "KMF00001"
    assert farmer["smartphone"] is True and farmer["internet"] is False
    assert farmer["languages"] == ["Marathi", "Hindi"] and farmer["age"] == 45
    assert farmer["submitted_at"].startswith("2026-12-01T13:00:00")   # stored as UTC
    assert farmer["source_response_id"].startswith("registration:")
    (farm,) = client.get("/farmers/KMF00001/farms").json()
    assert (farm["farm_area"], farm["latitude"], farm["longitude"]) == (2.5, 19.9975, 73.7898)
    assert farm["source_response_id"] == farmer["source_response_id"]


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
        registration(mobile="9123456780", age="forty"),
        registration(mobile="9123456781", district="Atlantis"),
    ])
    report = run(client, "registration", text)
    assert report.imported == 1
    reasons = [r["reason"] for r in report.rejected]
    assert "already registered as KMF00001" in reasons[0]
    assert "age: not a number" in reasons[1]
    assert "ref_districts" in reasons[2]
    rejects = client.get("/ingest/rejects").json()
    assert len(rejects) == 3 and "Second try" in [r["answers"]["farmer_name"] for r in rejects]
    # the failed rows left nothing behind
    assert len(client.get("/farmers").json()) == 1 and len(client.get("/farms").json()) == 1


def test_dry_run_saves_nothing(client):
    report = run(client, "registration", export("registration", [registration()]), dry_run=True)
    assert report.imported == 1 and report.dry_run
    assert client.get("/farmers").json() == []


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
    assert obs["observation_date"] == "2026-12-07" and obs["fertilizer_type"] == ["Urea", "NPK"]
    assert obs["mobile_number"] == "9876543210"


def test_weekly_before_registration_is_retried(client):
    text = export("weekly", [weekly()])
    first = run(client, "weekly", text)
    assert first.imported == 0 and "import Registration first" in first.rejected[0]["reason"]
    assert len(client.get("/ingest/rejects?form=weekly").json()) == 1

    run(client, "registration", export("registration", [registration()]))
    second = run(client, "weekly", text)
    assert second.imported == 1
    assert client.get("/ingest/rejects").json() == []


@pytest.mark.parametrize("typed", ["+91 98765 43210", "kmf00001"])
def test_old_weekly_export_falls_back_to_typed_farmer_id(client, typed):
    """Exports from before the mobile question was added have no mobile_number column."""
    run(client, "registration", export("registration", [registration()]))
    text = export("weekly", [weekly(farmer_id=typed)], drop=("mobile_number",))
    assert run(client, "weekly", text).imported == 1
    assert client.get("/observations").json()[0]["farmer_id"] == "KMF00001"


def test_weekly_with_several_farms_needs_the_farm_id(client):
    run(client, "registration", export("registration", [registration()]))
    client.post("/farms", json={"farmer_id": "KMF00001", "farm_name": "Plot B"})
    report = run(client, "weekly", export("weekly", [weekly(), weekly(ts="2026/12/15 7:00:00 AM GMT+5:30",
                                                                    farm_id="kmp00002")]))
    assert report.imported == 2 and len(report.warnings) == 1
    assert [o["farm_id"] for o in client.get("/observations").json()] == [None, "KMP00002"]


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
