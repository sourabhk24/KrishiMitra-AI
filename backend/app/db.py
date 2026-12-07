"""Database engine, table reflection and the per-request connection.

Tables are REFLECTED from the live database rather than re-declared in
Python: db/schema.sql + db/migrations stay the single source of truth for
columns, and the API models in schemas.py are generated from them.
"""

from __future__ import annotations

from dataclasses import dataclass

from fastapi import Request
from sqlalchemy import MetaData, Table, create_engine
from sqlalchemy.engine import Engine

API_TABLES = ("farmers", "farms", "weekly_observations", "harvest_reports", "prunings",
              "ref_districts", "ref_crops", "risk_assessments", "alerts", "users", "ingest_rejects",
              "farmer_logins")


@dataclass
class Database:
    engine: Engine
    tables: dict[str, Table]


def connect(url: str) -> Database:
    engine = create_engine(url, pool_pre_ping=True)
    md = MetaData()
    md.reflect(bind=engine, only=list(API_TABLES))
    missing = set(API_TABLES) - set(md.tables)
    if missing:
        raise RuntimeError(f"tables missing {sorted(missing)} — run `python -m app.migrate` first")
    return Database(engine=engine, tables=dict(md.tables))


def get_conn(request: Request):
    """One transaction per request: committed on success, rolled back on error."""
    with request.app.state.db.engine.begin() as conn:
        yield conn
