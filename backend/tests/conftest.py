"""Test fixtures: a throwaway `<dbname>_test` database, freshly migrated per run.

Requires the dev Postgres (backend/docker-compose.yml). Tests are skipped,
not failed, when it isn't reachable.
"""

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg import sql

from app.config import settings
from app.main import create_app
from app.migrate import migrate

ADMIN_URL = settings.psycopg_url
TEST_DB = ADMIN_URL.rsplit("/", 1)[1] + "_test"
TEST_URL = ADMIN_URL.rsplit("/", 1)[0] + "/" + TEST_DB

DATA_TABLES = "alerts, risk_assessments, prunings, harvest_reports, weekly_observations, farms, farmers"


@pytest.fixture(scope="session")
def test_db_url():
    try:
        admin = psycopg.connect(ADMIN_URL, autocommit=True, connect_timeout=3)
    except psycopg.OperationalError as e:
        pytest.skip(f"Postgres not reachable ({e}); run: docker compose -f backend/docker-compose.yml up -d")
    with admin:
        admin.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(TEST_DB)))
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(TEST_DB)))
    migrate(TEST_URL, log=lambda *_: None)
    return TEST_URL


@pytest.fixture(scope="session")
def app(test_db_url):
    return create_app(test_db_url.replace("postgresql://", "postgresql+psycopg://", 1))


@pytest.fixture
def client(app, test_db_url):
    with psycopg.connect(test_db_url, autocommit=True) as conn:
        conn.execute(f"TRUNCATE {DATA_TABLES} RESTART IDENTITY CASCADE")
        # KMF/KMP id sequences aren't column-owned, so RESTART IDENTITY skips them.
        conn.execute("ALTER SEQUENCE farmer_id_seq RESTART; ALTER SEQUENCE farm_id_seq RESTART")
    return TestClient(app)


# ------------------------------------------------------------ data helpers

_mobile = iter(range(9000000000, 9999999999))


def new_farmer(client, **overrides) -> dict:
    body = {"mobile_number": str(next(_mobile)), "farmer_name": "Test Farmer",
            "district": "Nashik", "consent": True, **overrides}
    r = client.post("/farmers", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def new_farm(client, farmer_id: str, **overrides) -> dict:
    body = {"farmer_id": farmer_id, "farm_name": "Plot A", "farm_area": 2.5,
            "main_crop": "द्राक्षे (Grapes)", **overrides}
    r = client.post("/farms", json=body)
    assert r.status_code == 201, r.text
    return r.json()
