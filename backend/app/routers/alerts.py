from datetime import date

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.engine import Connection

from .. import crud
from ..alerts import make_sender, run_daily
from ..auth import require_admin
from ..db import Database, get_conn
from ..schemas import build_models


def build(db: Database) -> APIRouter:
    alerts, ra, farms = db.tables["alerts"], db.tables["risk_assessments"], db.tables["farms"]
    AlertRead = build_models(alerts, "Alert")[2]
    AssessmentRead = build_models(ra, "RiskAssessment")[2]
    router = APIRouter(tags=["alerts"])

    @router.post("/alerts/run", summary="Run the daily risk job now (all farms, admin only)",
                 dependencies=[Depends(require_admin)],
                 description="Normally scheduled daily. Fetches live weather for every farm, stores "
                             "assessments, creates alerts for HIGH risk and delivers pending ones "
                             "(with ALERT_SENDER=manual they stay pending for `python -m app.outbox`).")
    def run_now(request: Request, days: int = Query(7, ge=1, le=16)):
        return run_daily(request.app.state.db.engine, db.tables, days=days,
                         sender=make_sender(request.app.state.alert_sender)).to_dict()

    @router.get("/alerts", response_model=list[AlertRead], summary="List alerts (newest first)")
    def list_alerts(farm_id: str | None = None, farmer_id: str | None = None, status: str | None = None,
                    page: dict = Depends(crud.paging), conn: Connection = Depends(get_conn)):
        where = []
        if farm_id:
            where.append(alerts.c.farm_id == farm_id)
        if farmer_id:
            where.append(alerts.c.farmer_id == farmer_id)
        if status:
            where.append(alerts.c.status == status)
        return crud.list_rows(conn, alerts, *where, order_by=alerts.c.alert_id.desc(), **page)

    @router.get("/farms/{farm_id}/assessments", response_model=list[AssessmentRead],
                summary="Stored daily risk assessments for a farm")
    def farm_assessments(farm_id: str, date_from: date | None = None, level: str | None = None,
                         page: dict = Depends(crud.paging), conn: Connection = Depends(get_conn)):
        crud.get_or_404(conn, farms, farm_id)
        where = [ra.c.farm_id == farm_id]
        if date_from:
            where.append(ra.c.assessed_for >= date_from)
        if level:
            where.append(ra.c.level == level)
        return crud.list_rows(conn, ra, *where,
                              order_by=(ra.c.assessed_for.desc(), ra.c.disease), **page)

    return router
