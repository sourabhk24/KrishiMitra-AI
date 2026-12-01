"""Farm time-series records: weekly observations, harvest reports, prunings.

All three share the same shape (integer id, farm_id/farmer_id, a date), so
one factory builds their routers.
"""

from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy.engine import Connection

from .. import crud
from ..db import Database, get_conn
from ..schemas import build_models

# table, URL prefix, model name, date column
RECORDS = [
    ("weekly_observations", "/observations", "WeeklyObservation", "observation_date"),
    ("harvest_reports", "/harvests", "HarvestReport", "harvest_date"),
    ("prunings", "/prunings", "Pruning", "pruning_date"),
]


def _build_one(db: Database, table_name: str, prefix: str, name: str, date_col: str) -> APIRouter:
    table = db.tables[table_name]
    models = build_models(table, name)
    router = APIRouter(prefix=prefix, tags=[table_name])
    has_farmer = "farmer_id" in table.c
    dcol = table.c[date_col]

    @router.get("", response_model=list[models[2]], summary=f"List {table_name} (newest first)")
    def list_records(farm_id: str | None = None, farmer_id: str | None = None,
                     date_from: date | None = None, date_to: date | None = None,
                     page: dict = Depends(crud.paging), conn: Connection = Depends(get_conn)):
        where = []
        if farm_id:
            where.append(table.c.farm_id == farm_id)
        if farmer_id and has_farmer:
            where.append(table.c.farmer_id == farmer_id)
        if date_from:
            where.append(dcol >= date_from)
        if date_to:
            where.append(dcol <= date_to)
        return crud.list_rows(conn, table, *where, order_by=dcol.desc().nulls_last(), **page)

    crud.add_item_routes(router, table, models, key_type=int)
    return router


def build(db: Database) -> list[APIRouter]:
    return [_build_one(db, *spec) for spec in RECORDS]
