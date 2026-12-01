"""CLI:  python -m krishimitra_risk --district nashik --pruning-date 2026-10-05"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date

from .assess import assess, load_districts, weather_start
from .gdd import STAGE_KEYS, stage_for_gdd
from .weather import fetch_daily_weather

_BADGE = {"low": "  low ", "medium": " MED  ", "high": " HIGH "}


def _parse_args(argv):
    districts = load_districts()
    p = argparse.ArgumentParser(prog="krishimitra_risk",
                                description="Sensor-free grape disease-risk forecast (P1 rules engine).")
    loc = p.add_mutually_exclusive_group(required=True)
    loc.add_argument("--district", choices=sorted(districts), help="named grape-belt location")
    loc.add_argument("--latlon", nargs=2, type=float, metavar=("LAT", "LON"), help="farm coordinates")
    p.add_argument("--pruning-date", type=date.fromisoformat,
                   help="forward (fruit) pruning date, YYYY-MM-DD — enables GDD + stage")
    p.add_argument("--stage", choices=STAGE_KEYS, help="override growth stage instead of GDD estimate")
    p.add_argument("--days", type=int, default=7, help="forecast days (1-16, default 7)")
    p.add_argument("--json", action="store_true", help="print JSON instead of a table")
    args = p.parse_args(argv)
    if args.district:
        d = districts[args.district]
        args.lat, args.lon, args.place = d["lat"], d["lon"], d["name"]
    else:
        args.lat, args.lon = args.latlon
        args.place = f"{args.lat:.4f}, {args.lon:.4f}"
    return args


def main(argv=None) -> int:
    args = _parse_args(argv)
    today = date.today()
    if args.pruning_date and args.pruning_date > today:
        print("pruning date is in the future", file=sys.stderr)
        return 2

    days = fetch_daily_weather(args.lat, args.lon,
                               weather_start(args.pruning_date, today),
                               forecast_days=args.days, today=today)
    report = assess(days, today, args.pruning_date, args.stage)

    if args.json:
        print(json.dumps({"place": args.place, "lat": args.lat, "lon": args.lon,
                          "pruning_date": args.pruning_date.isoformat() if args.pruning_date else None,
                          "days": [r.to_dict() for r in report]},
                         ensure_ascii=False, indent=2))
        return 0

    print(f"KrishiMitra disease-risk forecast — {args.place}  (DRAFT thresholds, not NRCG-validated)")
    if report and report[0].gdd_cumulative is not None:
        s = stage_for_gdd(report[0].gdd_cumulative)
        print(f"GDD since pruning: {report[0].gdd_cumulative}  →  stage ≈ {s.name_en} / {s.name_mr}")
    print()
    names = [r.name_en for r in report[0].risks] if report else []
    print(f"{'date':<12}{'Tmin-Tmax':>11}{'RH%':>5}{'rain':>6}{'wet h':>6}  " + "".join(f"{n[:14]:>15}" for n in names))
    for r in report:
        w = r.weather
        tag = "*" if r.is_forecast else " "
        print(f"{r.day.isoformat()}{tag} {w['tmin']:>4.0f}-{w['tmax']:<4.0f}{w['rh_mean']:>5.0f}{w['rain_mm']:>6.1f}{w['wet_hours']:>6}  "
              + "".join(f"{_BADGE[x.level]:>15}" for x in r.risks))
    print("\n* = forecast.  Run with --json for the reasons behind each level.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
