"""Disease-risk endpoints — thin layer over the krishimitra_risk engine."""

from datetime import date
from urllib.error import URLError

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.engine import Connection

from krishimitra_risk import weather
from krishimitra_risk.assess import assess, load_districts, weather_start
from krishimitra_risk.gdd import STAGE_KEYS

from .. import crud
from ..db import Database, get_conn

DRAFT_NOTE = "Thresholds are drafts, not yet validated by NRCG. Not for spray decisions."


def run_forecast(lat: float, lon: float, pruning_date: date | None, stage: str | None, days: int) -> list[dict]:
    if stage and stage not in STAGE_KEYS:
        raise HTTPException(422, f"unknown stage {stage!r}; expected one of {STAGE_KEYS}")
    today = date.today()
    if pruning_date and pruning_date > today:
        raise HTTPException(422, "pruning date is in the future")
    try:
        wx = weather.fetch_daily_weather(lat, lon, weather_start(pruning_date, today),
                                         forecast_days=days, today=today)
    except (URLError, TimeoutError, KeyError, ValueError) as e:
        raise HTTPException(502, f"weather service unavailable: {e}") from e
    return [d.to_dict() for d in assess(wx, today, pruning_date, stage)]


def build(db: Database) -> APIRouter:
    farms, farmers, prunings = db.tables["farms"], db.tables["farmers"], db.tables["prunings"]
    router = APIRouter(tags=["risk"])
    engine_districts = load_districts()

    @router.get("/risk/forecast", summary="Disease risk for a district or coordinates")
    def forecast(district: str | None = Query(None, description=f"one of {sorted(engine_districts)}"),
                 lat: float | None = Query(None, ge=-90, le=90),
                 lon: float | None = Query(None, ge=-180, le=180),
                 pruning_date: date | None = None, stage: str | None = None,
                 days: int = Query(7, ge=1, le=16)):
        if district:
            d = engine_districts.get(district.lower())
            if not d:
                raise HTTPException(422, f"unknown district {district!r}")
            lat, lon = d["lat"], d["lon"]
        elif lat is None or lon is None:
            raise HTTPException(422, "give a district or both lat and lon")
        return {"lat": lat, "lon": lon, "pruning_date": pruning_date, "note": DRAFT_NOTE,
                "days": run_forecast(lat, lon, pruning_date, stage, days)}

    @router.get("/farms/{farm_id}/risk", summary="Disease risk for a registered farm",
                description="Uses the farm's coordinates (or its farmer's district as a fallback) "
                            "and the farm's most recent pruning on or before today.")
    def farm_risk(farm_id: str, stage: str | None = None, days: int = Query(7, ge=1, le=16),
                  conn: Connection = Depends(get_conn)):
        farm = crud.get_or_404(conn, farms, farm_id)

        if farm["latitude"] is not None and farm["longitude"] is not None:
            lat, lon, source = float(farm["latitude"]), float(farm["longitude"]), "farm coordinates"
        else:
            district = conn.execute(select(farmers.c.district)
                                    .where(farmers.c.farmer_id == farm["farmer_id"])).scalar()
            d = engine_districts.get((district or "").lower())
            if not d:
                raise HTTPException(422, f"farm {farm_id} has no latitude/longitude and its district "
                                         f"({district!r}) has no default location — set the farm's coordinates")
            lat, lon, source = d["lat"], d["lon"], f"{d['name']} district default"

        pruning = conn.execute(
            select(prunings).where(prunings.c.farm_id == farm_id, prunings.c.pruning_date <= date.today())
            .order_by(prunings.c.pruning_date.desc()).limit(1)).mappings().first()

        return {
            "farm_id": farm_id, "lat": lat, "lon": lon, "location_source": source,
            "pruning": dict(pruning) if pruning else None,
            "note": DRAFT_NOTE if pruning else DRAFT_NOTE + " No pruning recorded: GDD and stage unavailable.",
            "days": run_forecast(lat, lon, pruning["pruning_date"] if pruning else None, stage, days),
        }

    return router
