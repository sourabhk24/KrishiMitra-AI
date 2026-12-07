"""KrishiMitra AI backend — FastAPI application factory.

    uvicorn app.main:create_app --factory --reload      # from backend/

The factory reflects the database first and builds routes from the real
tables, so the database must be migrated before the app starts.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import Depends, FastAPI
from fastapi.responses import FileResponse, RedirectResponse
from sqlalchemy.exc import DBAPIError

from . import auth, crud
from .auth import authorize
from .config import settings
from .db import connect
from .farmer_auth import current_farmer
from .routers import alerts, farmer, farmers, farms, ingest, meta, records, risk

STATIC = Path(__file__).parent / "static"

API_DESCRIPTION = """
Core API for KrishiMitra AI (P2): farmers, farms, weekly observations,
harvest reports, pruning events, sensor-free disease risk and the
Google Forms responses import.

Field names equal the Google Forms `field` names and the columns in
`db/schema.sql`. `mobile_number` is the canonical farmer key.

**Login:** click **Authorize** (top right), enter your username + password.
Create the first admin with `python -m app.users create <name> --role admin`.

👉 For quick manual testing use the step-by-step page at [/tester](/tester).
"""


def create_app(database_url: str | None = None, jwt_secret: str | None = None,
               alert_sender: str | None = None) -> FastAPI:
    jwt_secret = jwt_secret or settings.jwt_secret
    if not jwt_secret or len(jwt_secret) < 32:
        raise RuntimeError(
            "JWT_SECRET is missing or too short. Put it in backend/.env, e.g.\n"
            "  echo \"JWT_SECRET=$(python3 -c 'import secrets; print(secrets.token_urlsafe(48))')\" >> backend/.env")
    db = connect(database_url or settings.database_url)

    app = FastAPI(title="KrishiMitra AI API", version="0.2.0", description=API_DESCRIPTION)
    app.state.db = db
    app.state.jwt_secret = jwt_secret
    app.state.token_minutes = settings.access_token_minutes
    app.state.alert_sender = alert_sender or settings.alert_sender
    app.add_exception_handler(DBAPIError, crud.db_error_handler)

    # Open: /health, /auth/token, /tester, /docs, /app, /farmer/login. Everything else needs a login;
    # viewers are read-only (auth.authorize), user admin, alert runs and
    # Forms imports are admin-only.
    protected = [Depends(authorize)]
    app.include_router(meta.build(db))
    app.include_router(auth.build(db))
    app.include_router(farmers.build(db), dependencies=protected)
    app.include_router(farms.build(db), dependencies=protected)
    for r in records.build(db):
        app.include_router(r, dependencies=protected)
    app.include_router(risk.build(db), dependencies=protected)
    app.include_router(alerts.build(db), dependencies=protected)
    app.include_router(ingest.build(db), dependencies=protected)

    # Farmer app: its own sign-in (mobile + PIN, app.farmer_auth). /farmer/login is
    # public like /auth/token; the rest needs a farmer token, not a staff one.
    farmer_login, farmer_api = farmer.build(db)
    app.include_router(farmer_login)
    app.include_router(farmer_api, dependencies=[Depends(current_farmer)])

    @app.get("/tester", include_in_schema=False)
    def tester():
        """Simple step-by-step page for manually testing the API."""
        return FileResponse(STATIC / "tester.html")

    @app.get("/app", include_in_schema=False)
    def farmer_app():
        """The farmer app: a phone-sized page over /farmer/*."""
        return FileResponse(STATIC / "farmer.html")

    @app.get("/", include_in_schema=False)
    def root():
        return RedirectResponse("/tester")

    return app
