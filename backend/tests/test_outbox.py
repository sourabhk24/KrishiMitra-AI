from urllib.parse import unquote

from app.alerts import ManualSender, make_sender
from app.outbox import mark_sent, mark_skipped, pending_messages, wa_number
from conftest import new_farm, new_farmer
from test_alerts import COLD_DRY, farm, run  # noqa: F401  (farm is a fixture)


def tables(app):
    return app.state.db.engine, app.state.db.tables


def test_manual_sender_leaves_alerts_pending(app, client, farm):
    s = run(app, sender=ManualSender())
    assert s.alerts_created == 1 and s.alerts_sent == 0
    alert = client.get("/alerts").json()[0]
    assert alert["status"] == "pending" and alert["channel"] is None


def test_one_message_per_farmer_with_whatsapp_link(app, client, farm):
    second = new_farm(client, farm["farmer_id"], farm_name="Plot B", latitude=20.1, longitude=74.2)
    run(app, sender=ManualSender())
    [m] = pending_messages(*tables(app))
    assert m.recipient == "9123400000" and len(m.alert_ids) == 2      # both plots, one message
    assert farm["farm_id"] in m.text and second["farm_id"] in m.text
    assert m.link.startswith("https://wa.me/919123400000?text=")
    assert unquote(m.link.split("text=", 1)[1]) == m.text


def test_hold_keeps_a_disease_pending(app, client, farm):
    run(app, sender=ManualSender())
    assert pending_messages(*tables(app), hold={"powdery_mildew"}) == []
    assert client.get("/alerts").json()[0]["status"] == "pending"


def test_mark_sent_and_skip_only_touch_pending(app, client, farm):
    other = new_farmer(client, mobile_number="9555500000")
    new_farm(client, other["farmer_id"], latitude=18.5, longitude=73.9)
    run(app, sender=ManualSender())
    a, b = sorted(x["alert_id"] for x in client.get("/alerts").json())

    assert mark_sent(*tables(app), [a]) == [a]
    assert mark_sent(*tables(app), [a]) == []                        # already sent
    assert mark_skipped(*tables(app), [b], "thresholds not validated") == [b]
    by_id = {x["alert_id"]: x for x in client.get("/alerts").json()}
    assert by_id[a]["status"] == "sent" and by_id[a]["channel"] == "manual" and by_id[a]["sent_at"]
    assert by_id[b]["status"] == "skipped" and by_id[b]["error"] == "thresholds not validated"
    assert pending_messages(*tables(app)) == []


def test_no_alerts_nothing_pending(app, client, farm):
    run(app, profile=COLD_DRY, sender=ManualSender())
    assert pending_messages(*tables(app)) == []


def test_api_run_uses_configured_sender(app, client, farm):
    from unittest import mock
    from test_alerts import POWDERY_HIGH, fake_weather
    app.state.alert_sender = "manual"
    try:
        with mock.patch("krishimitra_risk.weather.fetch_daily_weather", side_effect=fake_weather(POWDERY_HIGH)):
            body = client.post("/alerts/run", params={"days": 3}).json()
    finally:
        app.state.alert_sender = "log"
    assert body["alerts_created"] == 1 and body["alerts_sent"] == 0


def test_wa_number():
    assert wa_number("9123400000") == "919123400000"
    assert wa_number("+91 91234 00000") == "919123400000"


def test_make_sender():
    assert make_sender("manual").channel == "manual" and make_sender("log").channel == "log"
