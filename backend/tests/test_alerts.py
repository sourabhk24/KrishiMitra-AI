from datetime import date, timedelta
from unittest import mock

import pytest
from sqlalchemy import func, select

from krishimitra_risk.weather import DayWeather

from app.alerts import DEDUP_DAYS, LogSender, run_daily
from conftest import new_farm, new_farmer

TODAY = date(2026, 12, 1)
POWDERY_HIGH = dict(tmin=18, tmax=29, tmean=23.5, rh_mean=55, rain_mm=0, wet_hours=0, warm_hours=8, hot_hours=0)
COLD_DRY = dict(tmin=5, tmax=12, tmean=8.5, rh_mean=30, rain_mm=0, wet_hours=0, warm_hours=0, hot_hours=0)


def fake_weather(profile):
    def fetch(lat, lon, start, forecast_days=7, today=None):
        n = (today - start).days + forecast_days
        return [DayWeather(start + timedelta(days=i), **profile, is_forecast=start + timedelta(days=i) > today)
                for i in range(n)]
    return fetch


def run(app, today=TODAY, profile=POWDERY_HIGH, sender=None):
    with mock.patch("krishimitra_risk.weather.fetch_daily_weather", side_effect=fake_weather(profile)):
        return run_daily(app.state.db.engine, app.state.db.tables, today=today, sender=sender)


def count(app, table, *where):
    t = app.state.db.tables[table]
    with app.state.db.engine.connect() as c:
        return c.execute(select(func.count()).select_from(t).where(*where)).scalar()


@pytest.fixture
def farm(client):
    f = new_farmer(client, whatsapp_number="9123400000")
    p = new_farm(client, f["farmer_id"], farm_name="Plot A", latitude=20.08, longitude=74.11)
    client.post("/prunings", json={"farm_id": p["farm_id"], "pruning_date": "2026-10-05", "pruning_type": "forward"})
    return p


class RecordingSender:
    channel = "test"

    def __init__(self, fail_for=()):
        self.sent, self.fail_for = [], set(fail_for)

    def send(self, recipient, message):
        if recipient in self.fail_for:
            raise RuntimeError("provider down")
        self.sent.append((recipient, message))


def test_high_risk_creates_one_alert_and_sends_it(app, client, farm):
    sender = RecordingSender()
    s = run(app, sender=sender)
    assert s.farms_assessed == 1 and s.farms_skipped == []
    assert s.assessments_saved == 7 * 5                      # 7 days × 5 diseases
    assert s.alerts_created == 1 and s.alerts_sent == 1      # powdery mildew only

    (recipient, msg), = sender.sent
    assert recipient == "9123400000"                         # WhatsApp number preferred over mobile
    assert "भुरी" in msg and "Powdery Mildew" in msg and farm["farm_id"] in msg
    assert "spray" in msg.lower() and "ml" not in msg.split()  # advises consulting, never a dosage

    a = client.get("/alerts", params={"farm_id": farm["farm_id"]}).json()[0]
    assert (a["disease"], a["level"], a["status"], a["channel"]) == ("powdery_mildew", "high", "sent", "test")
    assert a["risk_from"] == TODAY.isoformat()


def test_rerun_upserts_and_does_not_duplicate(app, client, farm):
    run(app, sender=RecordingSender())
    s = run(app, sender=RecordingSender())
    assert s.alerts_created == 0
    assert count(app, "risk_assessments") == 35              # upserted, not doubled
    assert count(app, "alerts") == 1


def test_dedup_window_then_realert(app, client, farm):
    run(app)
    assert run(app, today=TODAY + timedelta(days=DEDUP_DAYS - 1)).alerts_created == 0
    assert run(app, today=TODAY + timedelta(days=DEDUP_DAYS)).alerts_created == 1


def test_low_risk_creates_no_alerts(app, client, farm):
    s = run(app, profile=COLD_DRY)
    assert s.alerts_created == 0 and s.assessments_saved == 35
    rows = client.get(f"/farms/{farm['farm_id']}/assessments", params={"level": "high"}).json()
    assert rows == []


def test_no_consent_is_skipped_not_sent(app, client):
    f = new_farmer(client, consent=False)
    new_farm(client, f["farmer_id"], latitude=20.0, longitude=74.0)
    sender = RecordingSender()
    s = run(app, sender=sender)
    assert s.alerts_created == 1 and s.alerts_skipped == 1 and sender.sent == []
    assert client.get("/alerts").json()[0]["status"] == "skipped"


def test_bad_farm_and_failed_send_do_not_stop_the_run(app, client, farm):
    # a farm with no coordinates in a district without a default location
    lost = new_farm(client, new_farmer(client, district="Nagpur")["farmer_id"])
    other = new_farmer(client, mobile_number="9555500000")
    new_farm(client, other["farmer_id"], latitude=18.5, longitude=73.9)

    sender = RecordingSender(fail_for={"9555500000"})
    s = run(app, sender=sender)
    assert [x["farm_id"] for x in s.farms_skipped] == [lost["farm_id"]]
    assert s.farms_assessed == 2 and s.alerts_sent == 1 and s.alerts_failed == 1
    failed = client.get("/alerts", params={"status": "failed"}).json()[0]
    assert failed["error"] == "provider down"


def test_api_run_endpoint(app, client, farm):
    with mock.patch("krishimitra_risk.weather.fetch_daily_weather", side_effect=fake_weather(POWDERY_HIGH)):
        r = client.post("/alerts/run", params={"days": 3})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["farms_assessed"] == 1 and body["assessments_saved"] == 3 * 5
    assert body["alerts_sent"] == 1                       # default LogSender
    assert len(client.get(f"/farms/{farm['farm_id']}/assessments").json()) == 15


def test_log_sender_channel():
    assert LogSender.channel == "log"
