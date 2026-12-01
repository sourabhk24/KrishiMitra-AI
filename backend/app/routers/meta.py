from fastapi import APIRouter, Depends
from sqlalchemy import select, text
from sqlalchemy.engine import Connection

from ..db import Database, get_conn


def build(db: Database) -> APIRouter:
    router = APIRouter(tags=["meta"])
    districts, crops = db.tables["ref_districts"], db.tables["ref_crops"]

    @router.get("/health", summary="Liveness + database check")
    def health(conn: Connection = Depends(get_conn)):
        version = conn.execute(text("SELECT max(version) FROM schema_migrations")).scalar()
        return {"status": "ok", "schema_version": version}

    @router.get("/reference/districts", response_model=list[str], summary="Valid district values")
    def list_districts(conn: Connection = Depends(get_conn)):
        return list(conn.execute(select(districts.c.district_name).order_by(districts.c.district_name)).scalars())

    @router.get("/reference/crops", response_model=list[str], summary="Valid crop values (as the forms store them)")
    def list_crops(conn: Connection = Depends(get_conn)):
        return list(conn.execute(select(crops.c.crop_name).order_by(crops.c.crop_name)).scalars())

    return router
