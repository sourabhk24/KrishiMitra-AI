from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile, status
from sqlalchemy.engine import Connection

from .. import crud
from ..auth import require_admin
from ..db import Database, get_conn
from ..ingest import IngestError, ingest_csv
from ..schemas import build_models


def build(db: Database) -> APIRouter:
    rejects = db.tables["ingest_rejects"]
    RejectRead = build_models(rejects, "IngestReject")[2]
    router = APIRouter(prefix="/ingest", tags=["ingest"])

    @router.post("/{form}", summary="Import a Google Forms responses CSV (admin only)",
                 dependencies=[Depends(require_admin)],
                 description="Upload the whole export each time: already-imported responses are skipped, "
                             "earlier rejects are retried. Import `registration` before `weekly`. "
                             "`dry_run=true` shows the result without saving anything.")
    def upload(form: Literal["registration", "weekly"], request: Request, file: UploadFile = File(...),
               dry_run: bool = False, date_order: Literal["dmy", "mdy"] | None = None):
        try:
            text = file.file.read().decode("utf-8-sig")
            report = ingest_csv(request.app.state.db.engine, db.tables, form, text,
                                date_order=date_order, dry_run=dry_run)
        except UnicodeDecodeError:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "file is not UTF-8 CSV") from None
        except IngestError as e:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(e)) from None
        return report.to_dict()

    @router.get("/rejects", response_model=list[RejectRead],
                summary="Responses that could not be imported yet (retried on every import)")
    def list_rejects(form: Literal["registration", "weekly"] | None = None,
                     page: dict = Depends(crud.paging), conn: Connection = Depends(get_conn)):
        where = [rejects.c.form == form] if form else []
        return crud.list_rows(conn, rejects, *where, order_by=rejects.c.submitted_at, **page)

    return router
