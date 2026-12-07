from datetime import date, timedelta
from unittest import mock

import pytest
from fastapi.testclient import TestClient

from app.alerts import ManualSender
from app.farmer_auth import MAX_FAILED, set_pin
from app.outbox import mark_sent
from conftest import new_farm, new_farmer
from test_alerts import POWDERY_HIGH, fake_weather, run

PIN = "123456"
YES, NO = "Yes / होय", "No / नाही"


def give_pin(app, farmer_id, pin=PIN):
    with app.state.db.engine.begin() as conn:
        set_pin(conn, app.state.db.tables["farmer_logins"], farmer_id, pin)


def sign_in(app, mobile, pin=PIN) -> TestClient:
    c = TestClient(app)
    r = c.post("/farmer/login", json={"mobile_number": mobile, "pin": pin})
    assert r.status_code == 200, r.text
    c.headers["Authorization"] = "Bearer " + r.json()["access_token"]
    return c


@pytest.fixture
def farmer(app, client):
    f = new_farmer(client, mobile_number="9876500001", farmer_name="Asha")
    p = new_farm(client, f["farmer_id"], latitude=20.0, longitude=73.8)
    give_pin(app, f["farmer_id"])
    return {"farmer": f, "farm": p, "c": sign_in(app, "9876500001")}


def weekly_answers(**overrides):
    return {"observation_date": date.today().isoformat(), "crop_stage": "फुलोरा (Flowering)",
            "crop_health": "चांगले (Good)", "disease_found": NO, "pest_found": NO,
            "foliar_spray": YES, "rainfall": NO, "irrigation_done": YES, "weekly_consent": YES} | overrides


# ------------------------------------------------------------ sign-in

def test_login_with_mobile_and_pin(app, farmer):
    me = farmer["c"].get("/farmer/me").json()
    assert me["farmer_name"] == "Asha" and [f["farm_id"] for f in me["farms"]] == [farmer["farm"]["farm_id"]]
    assert sign_in(app, "+91 98765 00001").get("/farmer/me").status_code == 200   # formatting ignored


def test_wrong_pin_and_unknown_mobile_look_the_same(app, farmer):
    a = TestClient(app).post("/farmer/login", json={"mobile_number": "9876500001", "pin": "000000"})
    b = TestClient(app).post("/farmer/login", json={"mobile_number": "9000000099", "pin": PIN})
    assert a.status_code == b.status_code == 401 and a.json() == b.json()


def test_lockout_after_too_many_wrong_pins(app, farmer):
    c = TestClient(app)
    for _ in range(MAX_FAILED):
        r = c.post("/farmer/login", json={"mobile_number": "9876500001", "pin": "000000"})
    assert "too many" in r.json()["detail"]
    r = c.post("/farmer/login", json={"mobile_number": "9876500001", "pin": PIN})   # right PIN, still locked
    assert r.status_code == 401 and "too many" in r.json()["detail"]
    give_pin(app, farmer["farmer"]["farmer_id"])                                    # staff reset unlocks
    assert c.post("/farmer/login", json={"mobile_number": "9876500001", "pin": PIN}).status_code == 200


def test_tokens_dont_cross_over(app, client, farmer):
    assert farmer["c"].get("/farmers").status_code == 401          # farmer token on staff API
    assert client.get("/farmer/me").status_code == 401             # staff token on farmer API
    assert TestClient(app).get("/farmer/me").status_code == 401


def test_revoked_pin_ends_the_session(app, farmer):
    logins = app.state.db.tables["farmer_logins"]
    with app.state.db.engine.begin() as conn:
        conn.execute(logins.delete())
    assert farmer["c"].get("/farmer/me").status_code == 401


def test_other_farmers_farm_is_not_found(app, client, farmer):
    other = new_farm(client, new_farmer(client)["farmer_id"])
    c = farmer["c"]
    assert c.get(f"/farmer/farms/{other['farm_id']}/risk").status_code == 404
    assert c.post("/farmer/prunings", json={"farm_id": other["farm_id"], "pruning_date": str(date.today()),
                                            "pruning_type": "back"}).status_code == 404
    assert c.post("/farmer/observations", json={"farm_id": other["farm_id"],
                                                "answers": weekly_answers()}).status_code == 404


# ------------------------------------------------------------ screens

def test_risk_for_my_farm(farmer):
    c, farm_id = farmer["c"], farmer["farm"]["farm_id"]
    c.post("/farmer/prunings", json={"farm_id": farm_id, "pruning_type": "forward",
                                     "pruning_date": str(date.today() - timedelta(days=50))})
    with mock.patch("krishimitra_risk.weather.fetch_daily_weather", side_effect=fake_weather(POWDERY_HIGH)):
        r = c.get(f"/farmer/farms/{farm_id}/risk", params={"days": 3})
    assert r.status_code == 200, r.text
    body = r.json()
    today = [d for d in body["days"] if d["day"] == str(date.today())][0]
    assert today["stage_name"]["name_en"] and {x["disease"] for x in today["risks"]} >= {"powdery_mildew"}
    assert body["pruning"]["pruning_type"] == "forward"


def test_alerts_show_only_sent_ones(app, client, farmer):
    run(app, sender=ManualSender())
    c = farmer["c"]
    assert c.get("/farmer/alerts").json() == []                   # pending: not shown yet
    ids = [a["alert_id"] for a in client.get("/alerts", params={"farmer_id": farmer["farmer"]["farmer_id"]}).json()]
    mark_sent(app.state.db.engine, app.state.db.tables, ids)
    [alert] = c.get("/farmer/alerts").json()
    assert alert["disease"] == "powdery_mildew" and "Powdery Mildew" in alert["message"]


def test_weekly_form_questions_come_from_the_definition(farmer):
    qs = {q["field"]: q for q in farmer["c"].get("/farmer/weekly-form").json()}
    assert "mobile_number" not in qs and "last_pruning_date" not in qs and "disease_photo" not in qs
    assert qs["crop_stage"]["required"] and "फुलोरा (Flowering)" in qs["crop_stage"]["options"]
    assert not qs["disease_name"]["required"]


def test_submit_weekly_report(client, farmer):
    c = farmer["c"]
    r = c.post("/farmer/observations", json={"farm_id": farmer["farm"]["farm_id"], "answers": weekly_answers(
        disease_found=YES, disease_name="भुरी (Powdery Mildew)", disease_severity="कमी (Low)")})
    assert r.status_code == 201, r.text
    [row] = client.get("/observations").json()          # staff API sees the same row as a form import
    assert row["farmer_id"] == farmer["farmer"]["farmer_id"] and row["mobile_number"] == "9876500001"
    assert row["disease_found"] is True and row["foliar_spray"] is True and row["rainfall"] is False
    assert row["disease_name"] == "भुरी (Powdery Mildew)" and row["submitted_at"]
    assert [o["obs_id"] for o in c.get("/farmer/observations").json()] == [r.json()["obs_id"]]


@pytest.mark.parametrize("answers, error", [
    ({"crop_stage": None}, "crop_stage"),                                   # required missing
    ({"crop_stage": "Ripe-ish"}, "not one of the options"),
    ({"rainfall": "maybe"}, "Yes or No"),
    ({"observation_date": str(date.today() + timedelta(days=2))}, "future"),
    ({"mobile_number": "9999999999"}, "unknown"),                           # can't set it from the app
])
def test_weekly_report_validation(farmer, answers, error):
    r = farmer["c"].post("/farmer/observations", json={"farm_id": farmer["farm"]["farm_id"],
                                                       "answers": weekly_answers(**answers)})
    assert r.status_code == 422 and error in r.text


def test_record_pruning(client, farmer):
    c, farm_id = farmer["c"], farmer["farm"]["farm_id"]
    day = str(date.today() - timedelta(days=10))
    assert c.post("/farmer/prunings", json={"farm_id": farm_id, "pruning_date": day,
                                            "pruning_type": "back"}).status_code == 201
    # same date again: corrects the type instead of failing
    assert c.post("/farmer/prunings", json={"farm_id": farm_id, "pruning_date": day,
                                            "pruning_type": "forward"}).status_code == 201
    assert c.get("/farmer/me").json()["farms"][0]["last_pruning"] == {"pruning_date": day, "pruning_type": "forward"}
    assert len(client.get("/prunings", params={"farm_id": farm_id}).json()) == 1
    future = str(date.today() + timedelta(days=1))
    assert c.post("/farmer/prunings", json={"farm_id": farm_id, "pruning_date": future,
                                            "pruning_type": "back"}).status_code == 422


def test_app_page_is_served(anon):
    r = anon.get("/app")
    assert r.status_code == 200 and "/farmer/login" in r.text
