"""Shared test setup: pytest hands these fixtures to any test that asks for them.

`client` needs no database. The database fixtures make one brand-new
throwaway database per test session on a local Postgres you control
(TEST_DATABASE_URL, default below), apply every file in db/migrations to it,
and drop it at the end. No real credentials are ever needed.
"""

import os
import sys
import uuid
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg import sql
from psycopg.rows import dict_row

from app import db as app_db
from app.main import app
from app.notify import SETTINGS

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "db"))
from migrate import apply_migrations  # noqa: E402  (db/migrate.py, the same runner Umesh uses)

ADMIN_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/postgres"
)


def _url_for(dbname: str) -> str:
    info = psycopg.conninfo.conninfo_to_dict(ADMIN_URL)
    info["dbname"] = dbname
    return psycopg.conninfo.make_conninfo(**info)


@pytest.fixture(autouse=True)
def no_real_email(monkeypatch):
    """Runs for every test: clears the email settings, so no test can send a real email."""
    for name in SETTINGS:
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def client():
    # TestClient calls the app directly in memory: no server, no network.
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(scope="session")
def test_db_url():
    """The address of a fresh database with every migration applied."""
    name = f"duo_api_test_{uuid.uuid4().hex[:12]}"
    try:
        admin = psycopg.connect(ADMIN_URL, autocommit=True)
    except psycopg.OperationalError as error:
        pytest.fail(
            f"Cannot reach the test Postgres at TEST_DATABASE_URL ({error}). "
            "Start a local Postgres 16 with pgvector; see services/api/README.md."
        )
    with admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    try:
        url = _url_for(name)
        apply_migrations(url)
        yield url
    finally:
        with psycopg.connect(ADMIN_URL, autocommit=True) as admin:
            admin.execute(
                sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(
                    sql.Identifier(name)
                )
            )


@pytest.fixture
def database(test_db_url, monkeypatch):
    """Point the app at the test database for one test, with a fresh pool."""
    app_db.close_pool()
    monkeypatch.setenv("DATABASE_URL", test_db_url)
    yield test_db_url
    app_db.close_pool()


@pytest.fixture
def db(test_db_url):
    """A direct connection whose changes are undone after each test."""
    with psycopg.connect(test_db_url, row_factory=dict_row) as conn:
        yield conn
        conn.rollback()
