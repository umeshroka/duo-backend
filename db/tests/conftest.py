"""Test harness: every test session gets a brand-new throwaway database.

Set TEST_DATABASE_URL to a local Postgres server you control (default below).
The harness creates a uniquely named database on it, applies every migration,
and drops it at the end. It never needs real credentials.
"""

import os
import sys
import uuid
from contextlib import contextmanager
from pathlib import Path

import psycopg
import pytest
from psycopg import sql

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from migrate import apply_migrations

ADMIN_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/postgres"
)


def _url_for(dbname: str) -> str:
    info = psycopg.conninfo.conninfo_to_dict(ADMIN_URL)
    info["dbname"] = dbname
    return psycopg.conninfo.make_conninfo(**info)


@contextmanager
def throwaway_database():
    """Create an empty, uniquely named database; drop it afterwards."""
    name = f"duo_test_{uuid.uuid4().hex[:12]}"
    with psycopg.connect(ADMIN_URL, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    try:
        yield _url_for(name)
    finally:
        with psycopg.connect(ADMIN_URL, autocommit=True) as admin:
            admin.execute(
                sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(
                    sql.Identifier(name)
                )
            )


@pytest.fixture(scope="session")
def fresh_db_url():
    with throwaway_database() as url:
        yield url


@pytest.fixture(scope="session")
def migrated_db_url(fresh_db_url):
    apply_migrations(fresh_db_url)
    return fresh_db_url


@pytest.fixture
def db(migrated_db_url):
    """A connection whose changes are rolled back after each test."""
    with psycopg.connect(migrated_db_url) as conn:
        yield conn
        conn.rollback()
