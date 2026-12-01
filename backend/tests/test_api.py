import re
from datetime import date, timedelta
from unittest import mock
from urllib.error import URLError

from krishimitra_risk.weather import DayWeather

from app.migrate import migrate
from conftest import new_farm, new_farmer


# ------------------------------------------------------------------ meta

def test_health_reports_schema_version(client):
    from app.config import settings
    from app.migrate import migration_files
    latest = migration_files(settings.db_dir)[-1][0]
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "schema_version": latest}


def test_reference_lists_use_form_values(client):
    assert "Nashik" in client.get("/reference/districts").json()
    assert "द्राक्षे (Grapes)" in client.get("/reference/crops").json()


def test_tester_page_and_root_redirect(client):
    r = client.get("/tester")
    assert r.status_code == 200 and "KrishiMitra API tester" in r.text
    assert client.get("/", follow_redirects=False).headers["location"] == "/tester"


def test_swagger_examples_are_valid(app):
    """Every pre-filled /docs example must pass validation, or 'Try it out' fails out of the box."""
    from app import examples
    from app.schemas import build_models
    spec = app.openapi()
    for table, body in examples.CREATE.items():
        create, update, _ = build_models(app.state.db.tables[table], "X")
        create.model_validate(body)
        update.model_validate(examples.UPDATE[table])
    post = spec["paths"]["/farmers"]["post"]["requestBody"]["content"]["application/json"]
    assert post["examples"]["minimal"]["value"]["district"] == "Nashik"


def test_swagger_example_flow_works_end_to_end(client):
    """The examples chain together: farmer → farm → observation/harvest/pruning."""
    from app import examples
    for path, table in (("/farmers", "farmers"), ("/farms", "farms"), ("/observations", "weekly_observations"),
                        ("/harvests", "harvest_reports"), ("/prunings", "prunings")):
        r = client.post(path, json=examples.CREATE[table])
        assert r.status_code == 201, (path, r.text)


def test_migrations_are_idempotent(test_db_url):
    assert migrate(test_db_url, log=lambda *_: None) == []


# ------------------------------------------------------------------ farmers

def test_create_farmer_issues_readable_id(client):
    f = new_farmer(client, languages=["Marathi", "Hindi"])
    assert re.fullmatch(r"KMF\d{5}", f["farmer_id"])
    assert f["languages"] == ["Marathi", "Hindi"]
    assert f["form_version"] == "v1" and f["ingested_at"]


def test_farmer_validation(client):
    ok = {"mobile_number": "9876543210", "farmer_name": "A", "consent": True}
    assert client.post("/farmers", json={**ok, "mobile_number": "12345"}).status_code == 422      # pattern
    assert client.post("/farmers", json={k: v for k, v in ok.items() if k != "consent"}).status_code == 422
    assert client.post("/farmers", json={**ok, "farmer_nmae": "typo"}).status_code == 422          # extra field
    r = client.post("/farmers", json={**ok, "district": "Atlantis"})                               # FK
    assert r.status_code == 422 and r.json()["constraint"] == "farmers_district_fkey"
    r = client.post("/farmers", json={**ok, "age": 5})                                             # CHECK
    assert r.status_code == 422 and "age" in r.json()["constraint"]


def test_duplicate_mobile_is_conflict(client):
    new_farmer(client, mobile_number="9123456789")
    r = client.post("/farmers", json={"mobile_number": "9123456789", "farmer_name": "B", "consent": True})
    assert r.status_code == 409


def test_farmer_read_update_delete(client):
    f = new_farmer(client, farmer_name="Ramesh Patil")
    fid = f["farmer_id"]
    assert client.get(f"/farmers/{fid}").json()["farmer_name"] == "Ramesh Patil"
    assert client.get(f"/farmers/by-mobile/{f['mobile_number']}").json()["farmer_id"] == fid
    assert client.get("/farmers", params={"q": "patil"}).json()[0]["farmer_id"] == fid

    r = client.patch(f"/farmers/{fid}", json={"village": "Pimpalgaon", "smartphone": True})
    assert r.status_code == 200 and r.json()["village"] == "Pimpalgaon"
    assert r.json()["farmer_name"] == "Ramesh Patil"  # untouched

    assert client.delete(f"/farmers/{fid}").status_code == 204
    assert client.get(f"/farmers/{fid}").status_code == 404
    assert client.get(f"/farmers/by-mobile/{f['mobile_number']}").status_code == 404


# ------------------------------------------------------------------ farms

def test_farm_belongs_to_farmer_and_cascades(client):
    f = new_farmer(client)
    farm = new_farm(client, f["farmer_id"], soil_type=["Black", "Red"])
    assert re.fullmatch(r"KMP\d{5}", farm["farm_id"])
    assert farm["farm_area"] == 2.5 and farm["soil_type"] == ["Black", "Red"]
    assert [x["farm_id"] for x in client.get(f"/farmers/{f['farmer_id']}/farms").json()] == [farm["farm_id"]]

    assert client.post("/farms", json={"farmer_id": "KMF99999"}).status_code == 422      # unknown farmer
    client.delete(f"/farmers/{f['farmer_id']}")
    assert client.get(f"/farms/{farm['farm_id']}").status_code == 404                     # ON DELETE CASCADE


# ------------------------------------------------------------------ records

def test_weekly_observations_filter_and_order(client):
    f = new_farmer(client)
    farm = new_farm(client, f["farmer_id"])
    for d in ("2026-11-01", "2026-11-15", "2026-11-08"):
        r = client.post("/observations", json={
            "farmer_id": f["farmer_id"], "farm_id": farm["farm_id"], "observation_date": d,
            "disease_found": True, "fertilizer_type": ["Urea"], "weekly_consent": True})
        assert r.status_code == 201, r.text

    rows = client.get("/observations", params={"farm_id": farm["farm_id"]}).json()
    assert [r["observation_date"] for r in rows] == ["2026-11-15", "2026-11-08", "2026-11-01"]
    rows = client.get("/observations", params={"farm_id": farm["farm_id"], "date_from": "2026-11-05"}).json()
    assert len(rows) == 2
    bad = client.post("/observations", json={"farm_id": farm["farm_id"], "health_rating": 7, "weekly_consent": True})
    assert bad.status_code == 422


def test_harvest_report_roundtrip(client):
    f = new_farmer(client)
    farm = new_farm(client, f["farmer_id"])
    r = client.post("/harvests", json={"farmer_id": f["farmer_id"], "farm_id": farm["farm_id"],
                                       "harvest_date": "2026-03-20", "total_yield": 12000.5,
                                       "selling_price_per_kg": 62, "harvest_consent": True})
    assert r.status_code == 201, r.text
    hid = r.json()["harvest_id"]
    assert client.patch(f"/harvests/{hid}", json={"crop_sold": True}).json()["crop_sold"] is True
    assert client.get("/harvests", params={"farmer_id": f["farmer_id"]}).json()[0]["total_yield"] == 12000.5


def test_prunings(client):
    farm = new_farm(client, new_farmer(client)["farmer_id"])
    body = {"farm_id": farm["farm_id"], "pruning_date": "2026-10-05", "pruning_type": "forward"}
    assert client.post("/prunings", json=body).status_code == 201
    assert client.post("/prunings", json=body).status_code == 409                       # same farm + date
    assert client.post("/prunings", json={**body, "pruning_date": "2026-04-10",
                                          "pruning_type": "sideways"}).status_code == 422


# ------------------------------------------------------------------ risk

def _fake_weather(start: date, n: int):
    return [DayWeather(start + timedelta(days=i), 15, 25, 20, 60, 0, 0, 8, 0) for i in range(n)]


def test_farm_risk_uses_latest_pruning_and_district_fallback(client):
    farm = new_farm(client, new_farmer(client, district="Sangli")["farmer_id"])
    today = date.today()
    for d, t in ((today - timedelta(days=200), "back"), (today - timedelta(days=10), "forward")):
        client.post("/prunings", json={"farm_id": farm["farm_id"], "pruning_date": d.isoformat(), "pruning_type": t})

    with mock.patch("krishimitra_risk.weather.fetch_daily_weather",
                    return_value=_fake_weather(today - timedelta(days=10), 14)) as f:
        r = client.get(f"/farms/{farm['farm_id']}/risk", params={"days": 3})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["location_source"] == "Sangli district default"
    assert body["pruning"]["pruning_type"] == "forward"
    assert body["days"][0]["gdd_cumulative"] == 110.0          # 11 days × 10 GDD
    assert {x["disease"] for x in body["days"][0]["risks"]} >= {"downy_mildew", "powdery_mildew"}
    assert f.call_args.args[:2] == (16.8524, 74.5815)


def test_farm_risk_prefers_farm_coordinates(client):
    farm = new_farm(client, new_farmer(client)["farmer_id"], latitude=20.08, longitude=74.11)
    with mock.patch("krishimitra_risk.weather.fetch_daily_weather",
                    return_value=_fake_weather(date.today() - timedelta(days=7), 14)):
        body = client.get(f"/farms/{farm['farm_id']}/risk").json()
    assert body["location_source"] == "farm coordinates" and body["pruning"] is None
    assert body["days"][0]["stage"] is None


def test_farm_risk_without_location_is_422(client):
    farm = new_farm(client, new_farmer(client, district="Nagpur")["farmer_id"])
    assert client.get(f"/farms/{farm['farm_id']}/risk").status_code == 422


def test_risk_forecast_errors(client):
    assert client.get("/risk/forecast").status_code == 422
    assert client.get("/risk/forecast", params={"district": "atlantis"}).status_code == 422
    with mock.patch("krishimitra_risk.weather.fetch_daily_weather", side_effect=URLError("offline")):
        assert client.get("/risk/forecast", params={"district": "Nashik"}).status_code == 502
