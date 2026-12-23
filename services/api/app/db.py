"""The API's connection to Postgres (Supabase in production).

The address comes from the DATABASE_URL setting, never from code. A small
pool (a set of open connections that requests take turns using) is opened
the first time a request needs the database, so the health check and the
tests that need no database still start without one.

Endpoints get a connection by asking for it:

    @app.get("/artworks")
    def list_artworks(conn = Depends(get_db)):
        return conn.execute("SELECT id, title_en FROM artworks").fetchall()

Rows come back as dicts ({"id": "CC09", "title_en": ...}). Each request's
changes are saved (committed) when it finishes normally and undone (rolled
back) if it raises an error. IDs are text (migration 0006), never UUIDs.
"""

import os
from collections.abc import Iterator

import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

POOL_MIN_SIZE = 1
POOL_MAX_SIZE = 10
# How long a request waits for a free connection before giving up (seconds).
POOL_TIMEOUT = 10

_pool: ConnectionPool | None = None


def database_url() -> str:
    """The Postgres address from the DATABASE_URL setting, or a clear error."""
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError(
            "DATABASE_URL is not set (put it in services/api/.env or the host's settings)"
        )
    return url


def get_pool() -> ConnectionPool:
    """The shared pool, opened on first use."""
    global _pool
    if _pool is None:
        _pool = ConnectionPool(
            database_url(),
            min_size=POOL_MIN_SIZE,
            max_size=POOL_MAX_SIZE,
            timeout=POOL_TIMEOUT,
            kwargs={"row_factory": dict_row},
            open=True,
        )
    return _pool


def close_pool() -> None:
    """Close every pooled connection (when the app stops, and between tests)."""
    global _pool
    if _pool is not None:
        _pool.close()
        _pool = None


def get_db() -> Iterator[psycopg.Connection]:
    """For endpoints: one pooled connection for the length of one request."""
    with get_pool().connection() as conn:
        yield conn
