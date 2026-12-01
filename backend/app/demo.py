"""Demo data for trying the features before real survey responses arrive (dev only).

    python -m app.demo create [--season 2026] [--farmers 24]   # (re)build the demo database
    python -m app.demo replay [--from 2026-10-01] [--to 2026-11-18]   # replay past weather
    python -m app.demo drop                                    # delete the demo database

`create` builds a separate `krishimitra_demo` database next to the real one:
  1. migrates it and copies your users, so the same login works
  2. writes made-up Registration + Weekly CSVs shaped like Google Forms
     exports to backend/.demo/, including typical mistakes (duplicate
     registration, unknown mobile, mobile typed into the Farmer ID box)
  3. imports them with app.ingest, then adds back + forward prunings

`replay` runs the daily alert job for every day of a past period, with real
weather from the Open-Meteo archive instead of the live forecast. The days
after each replayed "today" use the weather that actually happened, i.e. a
perfect forecast. Alerts are recorded with channel 'replay', never sent.

Demo farmers all have mobile numbers 99999 00001, 99999 00002, ... The real
database is never touched (except to read the users table).

Run the API on the demo data:
    DATABASE_URL=postgresql+psycopg://krishimitra:krishimitra@127.0.0.1:5433/krishimitra_demo \\
        ../.venv/bin/uvicorn app.main:create_app --factory --reload
"""

from __future__ import annotations

import argparse
import csv
import logging
import random
import sys
from dataclasses import replace
from datetime import date, datetime, time, timedelta
from pathlib import Path

import psycopg
from psycopg import sql
from sqlalchemy import func, select, text
from sqlalchemy.engine import Engine

from krishimitra_risk import weather

from .alerts import run_daily
from .config import REPO_ROOT, settings
from .db import connect
from .ingest import Report, ingest_csv, load_questions
from .migrate import migrate
from .risk_service import ENGINE_DISTRICTS

DEMO_DB = "krishimitra_demo"
DEMO_DIR = REPO_ROOT / "backend" / ".demo"
MOBILE_PREFIX = "99999"            # demo farmers: 9999900001, 9999900002, ...
UNREGISTERED_MOBILE = "9999900999"
YES, NO = "Yes / होय", "No / नाही"
GRAPES = "द्राक्षे (Grapes)"

FIRST_NAMES = ["Ramesh", "Suresh", "Sunita", "Vijay", "Anil", "Kavita", "Sanjay", "Prakash", "Manisha",
               "Dattatray", "Ganesh", "Shobha", "Balasaheb", "Nitin", "Rekha", "Santosh", "Vaishali", "Ashok"]
SURNAMES = ["Patil", "Pawar", "Jadhav", "Shinde", "Kadam", "More", "Deshmukh", "Gaikwad", "Bhosale",
            "Sonawane", "Kale", "Thorat", "Mane", "Salunkhe"]
# district → (village, taluka, PIN)
PLACES = {
    "Nashik": [("Niphad", "Niphad", "422303"), ("Pimpalgaon Baswant", "Niphad", "422209"),
               ("Dindori", "Dindori", "422202"), ("Ojhar", "Niphad", "422206"), ("Lasalgaon", "Niphad", "422306")],
    "Sangli": [("Tasgaon", "Tasgaon", "416312"), ("Miraj", "Miraj", "416410"), ("Palus", "Palus", "416310"),
               ("Kavathe Mahankal", "Kavathe Mahankal", "416405")],
    "Pune": [("Baramati", "Baramati", "413102"), ("Indapur", "Indapur", "413106"), ("Junnar", "Junnar", "410502")],
}
VARIETIES = ["Thompson Seedless", "Sonaka", "Sharad Seedless", "Manik Chaman", "Krishna Seedless"]
DISEASES_SEEN = ["Downy mildew / केवडा", "Powdery mildew / भुरी", "Anthracnose / करपा"]

log = logging.getLogger("krishimitra.demo")


# ------------------------------------------------------------ database

def demo_url(psycopg_style: bool = False) -> str:
    base = settings.psycopg_url if psycopg_style else settings.database_url
    url = base.rsplit("/", 1)[0] + "/" + DEMO_DB
    assert url.endswith("_demo"), url   # never point demo commands at the real database
    return url


def _server_url() -> str:
    """Maintenance connection (the 'postgres' database) for CREATE/DROP DATABASE."""
    return settings.psycopg_url.rsplit("/", 1)[0] + "/postgres"


def _real_users() -> list[tuple]:
    if settings.psycopg_url.rsplit("/", 1)[1] == DEMO_DB:
        return []
    with psycopg.connect(settings.psycopg_url) as conn:
        return conn.execute("SELECT username, full_name, password_hash, role, is_active FROM users").fetchall()


def drop_demo_db() -> None:
    with psycopg.connect(_server_url(), autocommit=True) as conn:
        conn.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(DEMO_DB)))


def create_demo_db() -> None:
    users = _real_users()
    drop_demo_db()
    with psycopg.connect(_server_url(), autocommit=True) as conn:
        conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(DEMO_DB)))
    migrate(demo_url(psycopg_style=True), log=lambda *_: None)
    with psycopg.connect(demo_url(psycopg_style=True)) as conn:
        for u in users:
            conn.execute("INSERT INTO users (username, full_name, password_hash, role, is_active) "
                         "VALUES (%s, %s, %s, %s, %s)", u)


# ------------------------------------------------------------ made-up responses

def _forms_timestamp(d: date, rng: random.Random) -> str:
    """'2026/10/07 8:15:32 AM GMT+5:30', as in a Google Forms CSV download."""
    t = time(rng.randint(6, 21), rng.randint(0, 59), rng.randint(0, 59))
    return datetime.combine(d, t).strftime("%Y/%m/%d %-I:%M:%S %p GMT+5:30")


def _generic(q, rng: random.Random) -> str:
    if q.type in ("dropdown", "multipleChoice"):
        return rng.choice(q.options)
    if q.type == "checkbox":
        return ", ".join(rng.sample(q.options, rng.randint(1, min(3, len(q.options)))))
    if q.type == "yesno":
        return YES if rng.random() < 0.7 else NO
    if q.type == "rating":
        return str(rng.randint(3, 5))
    return ""          # free text, photos: usually left empty


def _row(form: str, answers: dict, rng: random.Random) -> dict:
    return {q.field: answers[q.field] if q.field in answers else _generic(q, rng) for q in load_questions(form)}


def _stage(days_since_pruning: int) -> str:
    for limit, stage in ((30, "Vegetative"), (50, "Flowering"), (110, "Fruit Formation"), (140, "Ripening")):
        if days_since_pruning < limit:
            return stage
    return "Harvest Ready"


def make_farmers(n: int, season: int, rng: random.Random) -> list[dict]:
    districts = [d for d in ("Nashik", "Sangli", "Pune") for _ in range({"Nashik": 5, "Sangli": 3, "Pune": 2}[d])]
    farmers = []
    for i in range(1, n + 1):
        district = districts[(i - 1) % len(districts)]
        village, taluka, pin = rng.choice(PLACES[district])
        base = ENGINE_DISTRICTS[district.lower()]
        farmers.append({
            "i": i, "name": f"{rng.choice(FIRST_NAMES)} {rng.choice(SURNAMES)}",
            "mobile": f"{MOBILE_PREFIX}{i:05d}", "district": district, "village": village, "taluka": taluka,
            "pin": pin, "lat": round(base["lat"] + rng.uniform(-0.12, 0.12), 4),
            "lon": round(base["lon"] + rng.uniform(-0.12, 0.12), 4), "variety": rng.choice(VARIETIES),
            "back": date(season, 4, rng.randint(1, 30)),
            "forward": date(season, 9, 15) + timedelta(days=rng.randint(0, 35)),
            "registered": date(season, 9, 20) + timedelta(days=rng.randint(0, 10)),
        })
    return farmers


def registration_rows(farmers: list[dict], rng: random.Random) -> list[dict]:
    rows = []
    for f in farmers:
        area = round(rng.uniform(1, 12), 1)
        gps = ["https://www.google.com/maps/@{lat},{lon},15z", "{lat}, {lon}", "https://maps.app.goo.gl/x{i}Demo",
               ""][f["i"] % 4].format(**f)
        answers = {
            "Timestamp": _forms_timestamp(f["registered"], rng),
            "farmer_name": f["name"], "mobile_number": f["mobile"],
            "whatsapp_number": f["mobile"] if f["i"] % 2 else "",
            "age": str(rng.randint(24, 68)), "village": f["village"], "taluka": f["taluka"],
            "district": f["district"], "state": "Maharashtra", "pincode": f["pin"], "gps_location": gps,
            "farm_name": f"{f['village']} vineyard", "farm_area": str(area),
            "current_crops": GRAPES, "main_crop": GRAPES, "crop_variety": f["variety"],
            "average_yield": str(int(area * rng.randint(8, 14)) * 1000),
            "consent": NO if f["i"] in (5, 17) else YES,
        }
        rows.append(_row("registration", answers, rng) | {"Timestamp": answers["Timestamp"]})
    # A farmer who registered twice: the second submission is held back for review.
    if len(rows) > 3:
        again = dict(rows[3], farm_area="9.5",
                     Timestamp=_forms_timestamp(farmers[3]["registered"] + timedelta(days=3), rng))
        rows.append(again)
    return rows


def weekly_rows(farmers: list[dict], first: date, last: date, rng: random.Random) -> list[dict]:
    rows = []
    monday = first - timedelta(days=first.weekday())
    while monday <= last:
        for f in farmers:
            if monday < f["registered"] or rng.random() > 0.75:
                continue
            age = (monday - f["forward"]).days if monday >= f["forward"] else (monday - f["back"]).days
            disease = rng.random() < 0.2
            rain = rng.random() < 0.3
            typed_id = rng.choice([f["mobile"], f["name"], "-", "माहित नाही"])
            answers = {
                "Timestamp": _forms_timestamp(monday + timedelta(days=rng.randint(0, 2)), rng),
                "farmer_id": typed_id, "farmer_name": f["name"], "mobile_number": f["mobile"],
                "farm_id": "-", "observation_date": monday.isoformat(), "district": f["district"],
                "crop_name": GRAPES, "crop_variety": f["variety"], "crop_stage": _stage(age),
                "crop_age": str(age), "plant_height": str(rng.randint(120, 200)),
                "irrigation_frequency": str(rng.randint(1, 5)), "fertilizer_quantity": str(rng.randint(10, 60)),
                "disease_found": YES if disease else NO,
                "disease_name": rng.choice(DISEASES_SEEN) if disease else "",
                "disease_severity": rng.choice(["Low", "Medium", "High"]) if disease else "",
                "rainfall": YES if rain else NO, "estimated_rainfall": str(rng.randint(2, 40)) if rain else "",
                "sensor_installed": NO, "available_sensors": "", "weekly_consent": YES,
            }
            rows.append(_row("weekly", answers, rng) | {"Timestamp": answers["Timestamp"]})
        monday += timedelta(days=7)
    if rows:
        # Old-style row: no mobile, number typed (with +91) into the Farmer ID box → matched by fallback.
        f = farmers[0]
        own = next((r for r in rows if r["mobile_number"] == f["mobile"]), rows[0])
        rows.append(dict(own, mobile_number="", farmer_id=f"+91 {f['mobile'][:5]} {f['mobile'][5:]}",
                         Timestamp=_forms_timestamp(last, rng)))
        # Someone who never registered → held back.
        rows.append(dict(rows[0], mobile_number=UNREGISTERED_MOBILE, farmer_name="Unknown Farmer",
                         Timestamp=_forms_timestamp(last, rng)))
    return rows


def write_csv(path: Path, form: str, rows: list[dict]) -> None:
    questions = load_questions(form)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["Timestamp"] + [q.title for q in questions])
        for r in rows:
            w.writerow([r["Timestamp"]] + [r.get(q.field, "") for q in questions])


def add_prunings(engine: Engine, tables: dict, farmers: list[dict]) -> int:
    farms, fr, prunings = tables["farms"], tables["farmers"], tables["prunings"]
    by_mobile = {f["mobile"]: f for f in farmers}
    with engine.begin() as conn:
        rows = conn.execute(select(farms.c.farm_id, fr.c.mobile_number)
                            .join(fr, fr.c.farmer_id == farms.c.farmer_id)).all()
        values = [{"farm_id": farm_id, "pruning_date": by_mobile[mobile][kind], "pruning_type": kind}
                  for farm_id, mobile in rows if mobile in by_mobile for kind in ("back", "forward")]
        if values:
            conn.execute(prunings.insert().values(values))
    return len(values)


def generate(engine: Engine, tables: dict, *, season: int, n_farmers: int, out_dir: Path,
             seed: int = 7, until: date | None = None) -> tuple[Report, Report, int]:
    """Write the demo CSVs to out_dir and import them. Returns (registration, weekly, prunings added)."""
    rng = random.Random(seed)
    farmers = make_farmers(n_farmers, season, rng)
    last = min(until or date.today(), date(season + 1, 2, 28))
    write_csv(out_dir / "registration.csv", "registration", registration_rows(farmers, rng))
    write_csv(out_dir / "weekly.csv", "weekly", weekly_rows(farmers, date(season, 10, 1), last, rng))
    reg = ingest_csv(engine, tables, "registration", (out_dir / "registration.csv").read_text(encoding="utf-8"))
    wk = ingest_csv(engine, tables, "weekly", (out_dir / "weekly.csv").read_text(encoding="utf-8"))
    return reg, wk, add_prunings(engine, tables, farmers)


# ------------------------------------------------------------ historical replay

class ArchiveWeather:
    """Stand-in for weather.fetch_daily_weather that serves a past period from the archive API.

    One archive call per location (rounded to 0.1°, about 10 km) covers the whole replay.
    """

    def __init__(self, first: date, last: date, fetch_archive=weather.fetch_archive_weather):
        self.first, self.last, self.fetch_archive, self.cache = first, last, fetch_archive, {}

    def __call__(self, lat, lon, start, forecast_days=7, today=None):
        end = today + timedelta(days=forecast_days - 1)
        if start < self.first or end > self.last:
            raise ValueError(f"replay weather covers {self.first}..{self.last}, asked for {start}..{end}")
        key = (round(lat, 1), round(lon, 1))
        if key not in self.cache:
            self.cache[key] = self.fetch_archive(*key, self.first, self.last)
        return [replace(d, is_forecast=d.day > today) for d in self.cache[key] if start <= d.day <= end]


class ReplaySender:
    """Marks replayed alerts as delivered on channel 'replay'; nothing is sent."""
    channel = "replay"

    def send(self, recipient: str, message: str) -> None:
        pass


def replay(engine: Engine, tables: dict, first: date, last: date, *, days: int = 7, fetch=None) -> dict:
    """Run the daily job for every day first..last on archive weather. Clears earlier results first."""
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE alerts, risk_assessments RESTART IDENTITY"))
        earliest = conn.execute(select(func.min(tables["prunings"].c.pruning_date))
                                .where(tables["prunings"].c.pruning_date <= last)).scalar()
    weather_first = min(earliest or first, first - timedelta(days=7))
    fetch = fetch or ArchiveWeather(weather_first, last + timedelta(days=days - 1))
    skipped = set()
    day = first
    while day <= last:
        s = run_daily(engine, tables, today=day, days=days, sender=ReplaySender(), fetch=fetch)
        skipped.update(f"{x['farm_id']}: {x['reason']}" for x in s.farms_skipped)
        day += timedelta(days=1)
    return {"first": first, "last": last, "skipped": sorted(skipped)}


def print_replay_summary(engine: Engine, tables: dict, result: dict) -> None:
    alerts, ra, farms, farmers = (tables[t] for t in ("alerts", "risk_assessments", "farms", "farmers"))
    month = func.to_char(alerts.c.risk_from, "YYYY-MM")
    with engine.connect() as conn:
        by_month = conn.execute(select(alerts.c.disease, month, func.count())
                                .group_by(alerts.c.disease, month)).all()
        by_district = conn.execute(
            select(farmers.c.district, alerts.c.disease, func.count(), func.count(alerts.c.farm_id.distinct()))
            .join(farms, farms.c.farm_id == alerts.c.farm_id).join(farmers, farmers.c.farmer_id == farms.c.farmer_id)
            .group_by(farmers.c.district, alerts.c.disease).order_by(farmers.c.district, alerts.c.disease)).all()
        levels = conn.execute(select(ra.c.disease, ra.c.level, func.count())
                              .where(ra.c.assessed_for.between(result["first"], result["last"]))
                              .group_by(ra.c.disease, ra.c.level)).all()

    print(f"\nReplayed {result['first']} → {result['last']} on archive weather.")
    months = sorted({m for _, m, _ in by_month})
    diseases = sorted({d for d, _, _ in levels})
    counts = {(d, m): n for d, m, n in by_month}
    print("\nAlerts by disease and month (one per farm × disease per week, at most):")
    print(f"  {'':22}" + "".join(f"{m:>9}" for m in months))
    for d in diseases:
        print(f"  {d:22}" + "".join(f"{counts.get((d, m), 0):>9}" for m in months))
    print("\nAlerts by district:")
    for district, disease, n, nfarms in by_district:
        print(f"  {district:8} {disease:22} {n:4} alert(s) on {nfarms} farm(s)")
    lv = {(d, l): n for d, l, n in levels}
    print("\nFarm-days per risk level (each day as assessed on that day):")
    print(f"  {'':22}{'low':>8}{'medium':>8}{'high':>8}")
    for d in diseases:
        print(f"  {d:22}" + "".join(f"{lv.get((d, l), 0):>8}" for l in ("low", "medium", "high")))
    for s in result["skipped"]:
        print(f"  ! skipped {s}")


# ------------------------------------------------------------ CLI

def _print_import(r: Report) -> None:
    print(f"  {r.form:12} {r.imported:3} imported, {len(r.rejected)} held back"
          + "".join(f"\n      ✗ {x['reason']}" for x in r.rejected))


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="python -m app.demo", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("create", help="(re)build the demo database with made-up responses")
    c.add_argument("--season", type=int, default=(date.today() - timedelta(days=60)).year,
                   help="year of the forward pruning (default: this season)")
    c.add_argument("--farmers", type=int, default=24)
    r = sub.add_parser("replay", help="run the alert job day by day on past (archive) weather")
    r.add_argument("--from", dest="first", type=date.fromisoformat, help="default: first forward pruning")
    r.add_argument("--to", dest="last", type=date.fromisoformat, help="default: latest day with archive data")
    sub.add_parser("drop", help="delete the demo database")
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.ERROR, format="%(levelname)s %(message)s")

    if args.cmd == "drop":
        drop_demo_db()
        print(f"dropped {DEMO_DB}")
        return 0

    if args.cmd == "create":
        create_demo_db()
        db = connect(demo_url())
        reg, wk, n_prunings = generate(db.engine, db.tables, season=args.season, n_farmers=args.farmers,
                                       out_dir=DEMO_DIR)
        print(f"created {DEMO_DB} (season {args.season}); CSVs in {DEMO_DIR}")
        _print_import(reg)
        _print_import(wk)
        print(f"  {'prunings':12} {n_prunings:3} added (back + forward per farm)")
        print("\nNext: python -m app.demo replay, then start the API on the demo database:\n"
              f"  DATABASE_URL={demo_url()} ../.venv/bin/uvicorn app.main:create_app --factory --reload")
        return 0

    db = connect(demo_url())
    latest = date.today() - timedelta(days=weather.ARCHIVE_LAG_DAYS + 7)
    last = args.last or latest
    if last > latest:
        print(f"error: archive weather only reaches about {latest + timedelta(days=6)}; use --to {latest} or earlier",
              file=sys.stderr)
        return 1
    if args.first:
        first = args.first
    else:
        pr = db.tables["prunings"]
        with db.engine.connect() as conn:
            first = conn.execute(select(func.min(pr.c.pruning_date))
                                 .where(pr.c.pruning_type == "forward", pr.c.pruning_date <= last)).scalar()
        if first is None:
            print("error: no prunings in the demo database; run `python -m app.demo create` first", file=sys.stderr)
            return 1
    print(f"replaying {first} → {last} ({(last - first).days + 1} days), fetching archive weather ...")
    result = replay(db.engine, db.tables, first, last)
    print_replay_summary(db.engine, db.tables, result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
