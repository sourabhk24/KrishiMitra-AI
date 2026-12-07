"""Farmer app API (/farmer/*): everything is scoped to the signed-in farmer.

`login` is public (like /auth/token); the rest is mounted with
Depends(current_farmer). Staff tokens don't work here and farmer tokens
don't work on the staff API.

The weekly report uses the Weekly Google Form's questions
(google_forms/definitions/WeeklyQuestions.js) and the same answer
conversion as the Forms import, so app and form rows look the same.
"""

from datetime import date, datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Request
from krishimitra_risk.gdd import STAGES
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.engine import Connection

from .. import crud
from ..db import Database
from ..farmer_auth import CurrentFarmer, LoginFailed, check_login, create_farmer_token
from ..ingest import RowError, convert, load_questions
from ..risk_service import DRAFT_NOTE, RiskInputError, WeatherUnavailable, farm_context, forecast
from ..schemas import build_models

# Weekly form questions the app doesn't ask: it knows who the farmer is, the
# pruning has its own screen, and photo upload comes later.
WEEKLY_SKIP = {"farmer_name", "mobile_number", "last_pruning_date", "last_pruning_type", "disease_photo"}
PRUNING_MAX_AGE_DAYS = 400


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LoginIn(_In):
    mobile_number: str = Field(max_length=20)
    pin: str = Field(max_length=6)


class WeeklyIn(_In):
    farm_id: str
    answers: dict[str, str | list[str] | None]


class PruningIn(_In):
    farm_id: str
    pruning_date: date
    pruning_type: Literal["forward", "back"]


def weekly_questions():
    return [q for q in load_questions("weekly") if q.field not in WEEKLY_SKIP]


STAGE_NAMES = {s["key"]: {"name_en": s["name_en"], "name_mr": s["name_mr"]} for s in STAGES}


def build(db: Database) -> tuple[APIRouter, APIRouter]:
    """(public router with /farmer/login, router for everything else)."""
    t = db.tables
    farmers, farms, prunings, alerts, weekly = (t[n] for n in ("farmers", "farms", "prunings", "alerts",
                                                                "weekly_observations"))
    WeeklyCreate = build_models(weekly, "WeeklyObservation")[0]
    public = APIRouter(prefix="/farmer", tags=["farmer app"])
    router = APIRouter(prefix="/farmer", tags=["farmer app"])

    def own_farm(conn: Connection, farmer: dict, farm_id: str) -> dict:
        farm = conn.execute(select(farms).where(farms.c.farm_id == farm_id,
                                                farms.c.farmer_id == farmer["farmer_id"])).mappings().first()
        if farm is None:
            raise HTTPException(404, "farm not found")
        return dict(farm)

    @public.post("/login", summary="Farmer sign-in: mobile number + 6-digit PIN")
    def login(request: Request, body: LoginIn):
        # Own transaction, committed even when the PIN is wrong (counts failed attempts).
        with db.engine.begin() as conn:
            try:
                farmer = check_login(conn, t, body.mobile_number, body.pin)
            except LoginFailed as e:
                error = str(e)
            else:
                error = None
        if error:
            raise HTTPException(401, error)
        return {"access_token": create_farmer_token(farmer["farmer_id"], request.app.state.jwt_secret),
                "token_type": "bearer", "farmer": farmer}

    @router.get("/me", summary="The signed-in farmer and their vineyards")
    def me(farmer: CurrentFarmer):
        with db.engine.connect() as conn:
            plots = [dict(r) for r in conn.execute(
                select(farms.c.farm_id, farms.c.farm_name, farms.c.crop_variety, farms.c.farm_area)
                .where(farms.c.farmer_id == farmer["farmer_id"]).order_by(farms.c.farm_id)).mappings()]
            for p in plots:
                last = conn.execute(select(prunings.c.pruning_date, prunings.c.pruning_type)
                                    .where(prunings.c.farm_id == p["farm_id"])
                                    .order_by(prunings.c.pruning_date.desc()).limit(1)).mappings().first()
                p["last_pruning"] = dict(last) if last else None
        keys = ("farmer_id", "farmer_name", "mobile_number", "village", "taluka", "district", "languages")
        return {k: farmer.get(k) for k in keys} | {"farms": plots}

    @router.get("/farms/{farm_id}/risk", summary="Disease risk for one of my vineyards")
    def farm_risk(farm_id: str, farmer: CurrentFarmer, days: int = Query(7, ge=1, le=16)):
        with db.engine.connect() as conn:
            farm = own_farm(conn, farmer, farm_id)
            try:
                ctx = farm_context(conn, t, farm, date.today())
            except RiskInputError as e:
                raise HTTPException(422, str(e)) from e
        pruned = ctx.pruning["pruning_date"] if ctx.pruning else None
        try:
            report = forecast(ctx.lat, ctx.lon, pruned, None, days, date.today())
        except RiskInputError as e:
            raise HTTPException(422, str(e)) from e
        except WeatherUnavailable as e:
            raise HTTPException(502, str(e)) from e
        return {
            "farm_id": farm_id, "location_source": ctx.location_source,
            "pruning": {"pruning_date": pruned, "pruning_type": ctx.pruning["pruning_type"]} if ctx.pruning else None,
            "note": DRAFT_NOTE,
            "days": [{"day": d.day, "is_forecast": d.is_forecast, "stage": d.stage,
                      "stage_name": STAGE_NAMES.get(d.stage),
                      "risks": [{k: r.to_dict()[k] for k in ("disease", "name_en", "name_mr", "level", "reasons")}
                                for r in d.risks]} for d in report],
        }

    @router.get("/alerts", summary="Alerts sent to me (newest first)")
    def my_alerts(farmer: CurrentFarmer, limit: int = Query(30, ge=1, le=100)):
        cols = (alerts.c.alert_id, alerts.c.farm_id, alerts.c.disease, alerts.c.level,
                alerts.c.risk_from, alerts.c.message, alerts.c.sent_at)
        with db.engine.connect() as conn:
            return [dict(r) for r in conn.execute(
                select(*cols).where(alerts.c.farmer_id == farmer["farmer_id"], alerts.c.status == "sent")
                .order_by(alerts.c.sent_at.desc().nulls_last(), alerts.c.alert_id.desc()).limit(limit)).mappings()]

    @router.get("/weekly-form", summary="Weekly report questions (from the Weekly Google Form)")
    def weekly_form(farmer: CurrentFarmer):
        return [{"field": q.field, "type": q.type, "title": q.title, "options": list(q.options),
                 "required": q.required} for q in weekly_questions()]

    @router.post("/observations", status_code=201, summary="Submit a weekly report")
    def submit_weekly(body: WeeklyIn, farmer: CurrentFarmer):
        questions = weekly_questions()
        unknown = set(body.answers) - {q.field for q in questions}
        if unknown:
            raise HTTPException(422, f"unknown questions: {sorted(unknown)}")
        values, missing = {}, []
        for q in questions:
            raw = body.answers.get(q.field)
            if isinstance(raw, list):
                raw = ";".join(raw)
            try:
                value = convert(q, raw, "dmy")
            except RowError as e:
                raise HTTPException(422, str(e)) from e
            if value is None:
                if q.required:
                    missing.append(q.field)
                continue
            if q.options and q.type in ("dropdown", "multipleChoice") and value not in q.options:
                raise HTTPException(422, f"{q.field}: not one of the options")
            values[q.field] = value
        if missing:
            raise HTTPException(422, f"please answer: {', '.join(missing)}")
        if values["observation_date"] > date.today():
            raise HTTPException(422, "observation_date is in the future")

        with db.engine.begin() as conn:
            own_farm(conn, farmer, body.farm_id)
            row = values | {"farmer_id": farmer["farmer_id"], "farm_id": body.farm_id,
                            "farmer_name": farmer["farmer_name"], "mobile_number": farmer["mobile_number"],
                            "submitted_at": datetime.now(timezone.utc)}
            saved = crud.insert(conn, weekly, WeeklyCreate.model_validate(row))
        return {"obs_id": saved["obs_id"], "observation_date": saved["observation_date"]}

    @router.get("/observations", summary="My recent weekly reports")
    def my_observations(farmer: CurrentFarmer, limit: int = Query(20, ge=1, le=100)):
        cols = (weekly.c.obs_id, weekly.c.farm_id, weekly.c.observation_date, weekly.c.crop_stage,
                weekly.c.crop_health, weekly.c.disease_found, weekly.c.disease_name, weekly.c.submitted_at)
        with db.engine.connect() as conn:
            return [dict(r) for r in conn.execute(
                select(*cols).where(weekly.c.farmer_id == farmer["farmer_id"])
                .order_by(weekly.c.observation_date.desc().nulls_last(), weekly.c.obs_id.desc())
                .limit(limit)).mappings()]

    @router.post("/prunings", status_code=201, summary="Record a pruning for one of my vineyards")
    def add_pruning(body: PruningIn, farmer: CurrentFarmer):
        today = date.today()
        if body.pruning_date > today:
            raise HTTPException(422, "pruning date is in the future")
        if body.pruning_date < today - timedelta(days=PRUNING_MAX_AGE_DAYS):
            raise HTTPException(422, "pruning date is more than a year ago")
        with db.engine.begin() as conn:
            own_farm(conn, farmer, body.farm_id)
            stmt = pg_insert(prunings).values(farm_id=body.farm_id, pruning_date=body.pruning_date,
                                              pruning_type=body.pruning_type, notes="from farmer app")
            conn.execute(stmt.on_conflict_do_update(
                index_elements=["farm_id", "pruning_date"],
                set_={"pruning_type": stmt.excluded.pruning_type, "notes": stmt.excluded.notes}))
        return body.model_dump()

    return public, router
