from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.engine import Connection

from .. import crud
from ..db import Database, get_conn
from ..schemas import MOBILE, build_models


def build(db: Database) -> APIRouter:
    farmers, farms = db.tables["farmers"], db.tables["farms"]
    models = build_models(farmers, "Farmer")
    Read = models[2]
    FarmRead = build_models(farms, "Farm")[2]
    router = APIRouter(prefix="/farmers", tags=["farmers"])

    @router.get("", response_model=list[Read], summary="List / search farmers")
    def list_farmers(district: str | None = None, q: str | None = None,
                     page: dict = Depends(crud.paging), conn: Connection = Depends(get_conn)):
        where = []
        if district:
            where.append(farmers.c.district == district)
        if q:
            where.append(farmers.c.farmer_name.ilike(f"%{q}%"))
        return crud.list_rows(conn, farmers, *where, **page)

    @router.get("/by-mobile/{mobile_number}", response_model=Read,
                summary="Find a farmer by mobile number (the canonical join key)")
    def by_mobile(mobile_number: MOBILE, conn: Connection = Depends(get_conn)):
        row = conn.execute(farmers.select().where(farmers.c.mobile_number == mobile_number)).mappings().first()
        if row is None:
            raise HTTPException(404, f"no farmer with mobile {mobile_number}")
        return dict(row)

    @router.get("/{farmer_id}/farms", response_model=list[FarmRead], summary="Farms owned by a farmer")
    def farmer_farms(farmer_id: str, conn: Connection = Depends(get_conn)):
        crud.get_or_404(conn, farmers, farmer_id)
        return crud.list_rows(conn, farms, farms.c.farmer_id == farmer_id, limit=500)

    crud.add_item_routes(router, farmers, models)
    return router
