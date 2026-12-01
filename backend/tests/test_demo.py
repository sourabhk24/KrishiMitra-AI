from datetime import date, timedelta

import pytest

from krishimitra_risk.weather import DayWeather

from app.demo import ArchiveWeather, MOBILE_PREFIX, demo_url, generate, replay
from app.ingest import ingest_csv, load_questions
from test_alerts import POWDERY_HIGH, count


def archive(profile=POWDERY_HIGH, calls=None):
    def fetch(lat, lon, first, last):
        if calls is not None:
            calls.append((lat, lon))
        return [DayWeather(first + timedelta(days=i), **profile) for i in range((last - first).days + 1)]
    return fetch


def test_demo_url_never_targets_the_real_database():
    assert demo_url().endswith("/krishimitra_demo") and demo_url(psycopg_style=True).endswith("/krishimitra_demo")


def test_generated_responses_go_through_the_real_import(app, client, tmp_path):
    db = app.state.db
    reg, wk, prunings = generate(db.engine, db.tables, season=2026, n_farmers=12, out_dir=tmp_path,
                                 until=date(2026, 11, 30))
    assert (tmp_path / "registration.csv").exists() and (tmp_path / "weekly.csv").exists()
    assert reg.imported == 12 and ["duplicate registration" in x["reason"] for x in reg.rejected] == [True]
    assert wk.imported > 50 and ["import Registration first" in x["reason"] for x in wk.rejected] == [True]
    # weekly responses reported most prunings; generate() filled in the rest (2 per farm)
    assert 0 < prunings < 24 and len(client.get("/prunings?limit=500").json()) == 24

    farmers = client.get("/farmers?limit=500").json()
    assert all(f["mobile_number"].startswith(MOBILE_PREFIX) for f in farmers)
    assert {f["district"] for f in farmers} == {"Nashik", "Sangli", "Pune"}
    farms = client.get("/farms?limit=500").json()
    assert sum(f["latitude"] is not None for f in farms) == 6        # Maps link or "lat, lon" pasted
    observations = client.get("/observations?limit=500").json()
    stages = next(q.options for q in load_questions("weekly") if q.field == "crop_stage")
    assert all(o["farm_id"] and o["last_pruning_date"] and o["crop_stage"] in stages for o in observations)

    # importing the same export again adds nothing
    again = ingest_csv(db.engine, db.tables, "weekly", (tmp_path / "weekly.csv").read_text(encoding="utf-8"))
    assert (again.imported, again.already_imported, len(again.rejected)) == (0, wk.imported, 1)


def test_archive_weather_slices_one_fetch_per_location():
    calls = []
    src = ArchiveWeather(date(2026, 9, 1), date(2026, 11, 30), fetch_archive=archive(calls=calls))
    today = date(2026, 10, 10)
    days = src(20.0012, 73.79, date(2026, 10, 3), forecast_days=7, today=today)
    assert (days[0].day, days[-1].day, len(days)) == (date(2026, 10, 3), date(2026, 10, 16), 14)
    assert [d.is_forecast for d in days] == [d.day > today for d in days]
    src(20.0049, 73.81, date(2026, 10, 4), forecast_days=7, today=today)     # same 0.1° cell
    assert calls == [(20.0, 73.8)]
    with pytest.raises(ValueError, match="replay weather covers"):
        src(20.0, 73.8, date(2026, 8, 1), forecast_days=7, today=today)


def test_replay_records_alerts_without_sending(app, client, tmp_path):
    db = app.state.db
    generate(db.engine, db.tables, season=2026, n_farmers=4, out_dir=tmp_path, until=date(2026, 11, 30))
    first, last = date(2026, 11, 1), date(2026, 11, 14)
    weather = ArchiveWeather(date(2026, 4, 1), last + timedelta(days=6), fetch_archive=archive())
    result = replay(db.engine, db.tables, first, last, fetch=weather)
    assert result["skipped"] == []
    alerts = client.get("/alerts?limit=500").json()
    # constant powdery-mildew weather: one alert per farm per DEDUP_DAYS window, all on the replay channel
    assert {a["disease"] for a in alerts} == {"powdery_mildew"}
    assert len(alerts) == 4 * 2
    assert {(a["status"], a["channel"]) for a in alerts} <= {("sent", "replay"), ("skipped", None)}
    # re-running starts from a clean slate
    replay(db.engine, db.tables, first, last, fetch=weather)
    assert count(app, "alerts") == 8
