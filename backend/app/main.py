"""KrishiMitra AI backend — FastAPI application factory.

    uvicorn app.main:create_app --factory --reload      # from backend/

The factory reflects the database first and builds routes from the real
tables, so the database must be migrated before the app starts.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, RedirectResponse
from sqlalchemy.exc import DBAPIError

from . import crud
from .config import settings
from .db import connect
from .routers import alerts, farmers, farms, meta, records, risk

STATIC = Path(__file__).parent / "static"

API_DESCRIPTION = """
Core API for KrishiMitra AI (P2): farmers, farms, weekly observations,
harvest reports, pruning events and sensor-free disease risk.

Field names equal the Google Forms `field` names and the columns in
`db/schema.sql`. `mobile_number` is the canonical farmer key.

👉 For quick manual testing use the step-by-step page at [/tester](/tester).
"""


def create_app(database_url: str | None = None) -> FastAPI:
    db = connect(database_url or settings.database_url)

    app = FastAPI(title="KrishiMitra AI API", version="0.1.0", description=API_DESCRIPTION)
    app.state.db = db
    app.add_exception_handler(DBAPIError, crud.db_error_handler)

    app.include_router(meta.build(db))
    app.include_router(farmers.build(db))
    app.include_router(farms.build(db))
    for r in records.build(db):
        app.include_router(r)
    app.include_router(risk.build(db))
    app.include_router(alerts.build(db))

    @app.get("/tester", include_in_schema=False)
    def tester():
        """Simple step-by-step page for manually testing the API."""
        return FileResponse(STATIC / "tester.html")

    @app.get("/", include_in_schema=False)
    def root():
        return RedirectResponse("/tester")

    return app
