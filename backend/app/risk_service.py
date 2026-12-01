"""Farm → location + pruning → weather → engine assessment.

Shared by the /risk endpoints and the daily alerts job. Raises plain
exceptions; callers decide how to surface them (HTTP error vs. job log).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from urllib.error import URLError

from sqlalchemy import Table, select
from sqlalchemy.engine import Connection

from krishimitra_risk import weather
from krishimitra_risk.assess import DayAssessment, assess, load_districts, weather_start
from krishimitra_risk.gdd import STAGE_KEYS

DRAFT_NOTE = "Thresholds are drafts, not yet validated by NRCG. Not for spray decisions."
ENGINE_DISTRICTS = load_districts()


class RiskInputError(ValueError):
    """Bad request input (unknown stage, future pruning, no location)."""


class WeatherUnavailable(RuntimeError):
    pass


@dataclass
class FarmContext:
    farm: dict
    lat: float
    lon: float
    location_source: str
    pruning: dict | None


def district_location(name: str | None) -> dict | None:
    return ENGINE_DISTRICTS.get((name or "").lower())


def farm_context(conn: Connection, tables: dict[str, Table], farm: dict, today: date) -> FarmContext:
    farmers, prunings = tables["farmers"], tables["prunings"]
    if farm["latitude"] is not None and farm["longitude"] is not None:
        lat, lon, source = float(farm["latitude"]), float(farm["longitude"]), "farm coordinates"
    else:
        district = conn.execute(select(farmers.c.district)
                                .where(farmers.c.farmer_id == farm["farmer_id"])).scalar()
        d = district_location(district)
        if not d:
            raise RiskInputError(f"farm {farm['farm_id']} has no latitude/longitude and its district "
                                 f"({district!r}) has no default location — set the farm's coordinates")
        lat, lon, source = d["lat"], d["lon"], f"{d['name']} district default"

    pruning = conn.execute(
        select(prunings).where(prunings.c.farm_id == farm["farm_id"], prunings.c.pruning_date <= today)
        .order_by(prunings.c.pruning_date.desc()).limit(1)).mappings().first()
    return FarmContext(farm, lat, lon, source, dict(pruning) if pruning else None)


def forecast(lat: float, lon: float, pruning_date: date | None, stage: str | None,
             days: int, today: date, weather_cache: dict | None = None,
             fetch=None) -> list[DayAssessment]:
    """fetch: weather source with fetch_daily_weather's signature (default: live Open-Meteo)."""
    if stage and stage not in STAGE_KEYS:
        raise RiskInputError(f"unknown stage {stage!r}; expected one of {STAGE_KEYS}")
    if pruning_date and pruning_date > today:
        raise RiskInputError("pruning date is in the future")

    start = weather_start(pruning_date, today)
    key = (round(lat, 2), round(lon, 2), start, days, today)
    wx = weather_cache.get(key) if weather_cache is not None else None
    if wx is None:
        try:
            wx = (fetch or weather.fetch_daily_weather)(lat, lon, start, forecast_days=days, today=today)
        except (URLError, TimeoutError, KeyError, ValueError) as e:
            raise WeatherUnavailable(f"weather service unavailable: {e}") from e
        if weather_cache is not None:
            weather_cache[key] = wx
    return assess(wx, today, pruning_date, stage)
