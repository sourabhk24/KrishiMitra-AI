"""Disease-risk endpoints — thin layer over app.risk_service."""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.engine import Connection

from .. import crud
from ..db import Database, get_conn
from ..risk_service import (DRAFT_NOTE, ENGINE_DISTRICTS, RiskInputError, WeatherUnavailable,
                            district_location, farm_context, forecast)


def _run(lat, lon, pruning_date, stage, days):
    try:
        return [d.to_dict() for d in forecast(lat, lon, pruning_date, stage, days, date.today())]
    except RiskInputError as e:
        raise HTTPException(422, str(e)) from e
    except WeatherUnavailable as e:
        raise HTTPException(502, str(e)) from e


def build(db: Database) -> APIRouter:
    router = APIRouter(tags=["risk"])

    @router.get("/risk/forecast", summary="Disease risk for a district or coordinates")
    def risk_forecast(district: str | None = Query(None, description=f"one of {sorted(ENGINE_DISTRICTS)}"),
                      lat: float | None = Query(None, ge=-90, le=90),
                      lon: float | None = Query(None, ge=-180, le=180),
                      pruning_date: date | None = None, stage: str | None = None,
                      days: int = Query(7, ge=1, le=16)):
        if district:
            d = district_location(district)
            if not d:
                raise HTTPException(422, f"unknown district {district!r}")
            lat, lon = d["lat"], d["lon"]
        elif lat is None or lon is None:
            raise HTTPException(422, "give a district or both lat and lon")
        return {"lat": lat, "lon": lon, "pruning_date": pruning_date, "note": DRAFT_NOTE,
                "days": _run(lat, lon, pruning_date, stage, days)}

    @router.get("/farms/{farm_id}/risk", summary="Disease risk for a registered farm",
                description="Uses the farm's coordinates (or its farmer's district as a fallback) "
                            "and the farm's most recent pruning on or before today.")
    def farm_risk(farm_id: str, stage: str | None = None, days: int = Query(7, ge=1, le=16),
                  conn: Connection = Depends(get_conn)):
        farm = crud.get_or_404(conn, db.tables["farms"], farm_id)
        try:
            ctx = farm_context(conn, db.tables, farm, date.today())
        except RiskInputError as e:
            raise HTTPException(422, str(e)) from e
        return {
            "farm_id": farm_id, "lat": ctx.lat, "lon": ctx.lon, "location_source": ctx.location_source,
            "pruning": ctx.pruning,
            "note": DRAFT_NOTE if ctx.pruning else DRAFT_NOTE + " No pruning recorded: GDD and stage unavailable.",
            "days": _run(ctx.lat, ctx.lon, ctx.pruning["pruning_date"] if ctx.pruning else None, stage, days),
        }

    return router
