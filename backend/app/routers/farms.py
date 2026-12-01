from fastapi import APIRouter, Depends
from sqlalchemy.engine import Connection

from .. import crud
from ..db import Database, get_conn
from ..schemas import build_models


def build(db: Database) -> APIRouter:
    farms = db.tables["farms"]
    models = build_models(farms, "Farm")
    router = APIRouter(prefix="/farms", tags=["farms"])

    @router.get("", response_model=list[models[2]], summary="List farms")
    def list_farms(farmer_id: str | None = None,
                   page: dict = Depends(crud.paging), conn: Connection = Depends(get_conn)):
        where = [farms.c.farmer_id == farmer_id] if farmer_id else []
        return crud.list_rows(conn, farms, *where, **page)

    crud.add_item_routes(router, farms, models)
    return router
