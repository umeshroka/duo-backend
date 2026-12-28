"""The database connection (app/db.py) and the throwaway test database.

The routes below are made inside the tests on a separate little app, so these
tests never add addresses to the real API.
"""

import psycopg
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import db as app_db
from app.main import app


def make_test_app() -> FastAPI:
    test_app = FastAPI()

    @test_app.get("/one")
    def one(conn: app_db.DbConnection):
        return conn.execute("SELECT 1 AS one").fetchone()

    @test_app.post("/artists/{artist_id}")
    def add_artist(artist_id: str, conn: app_db.DbConnection):
        conn.execute(
            "INSERT INTO artists (id, name_en) VALUES (%s, %s)", (artist_id, "Test artist")
        )
        return {"id": artist_id}

    @test_app.post("/artists/{artist_id}/then-fail")
    def add_artist_then_fail(artist_id: str, conn: app_db.DbConnection):
        conn.execute(
            "INSERT INTO artists (id, name_en) VALUES (%s, %s)", (artist_id, "Test artist")
        )
        raise RuntimeError("something went wrong after the insert")

    @test_app.post("/artists/{artist_id}/fail-at-save")
    def add_artist_fail_at_save(artist_id: str, conn: app_db.DbConnection):
        conn.execute(
            "INSERT INTO artists (id, name_en) VALUES (%s, %s)", (artist_id, "Test artist")
        )
        # A rule Postgres checks only when the changes are saved (committed):
        # the endpoint itself finishes without error, then the save fails.
        conn.execute(
            "CREATE TEMP TABLE save_check (v int UNIQUE DEFERRABLE INITIALLY DEFERRED)"
            " ON COMMIT DROP"
        )
        conn.execute("INSERT INTO save_check (v) VALUES (1), (1)")
        return {"saved": True}

    return test_app


# --- settings: no database needed -------------------------------------------


def test_database_url_comes_from_the_setting(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://someone@localhost/somewhere")
    assert app_db.database_url() == "postgresql://someone@localhost/somewhere"


def test_missing_database_url_gives_a_clear_error(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    app_db.close_pool()
    with pytest.raises(RuntimeError, match="DATABASE_URL is not set"):
        app_db.get_pool()


def test_health_check_needs_no_database(client, monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    app_db.close_pool()
    assert client.get("/health").json() == {"status": "ok"}
    assert app_db._pool is None


def test_api_methods_per_address(client):
    # The database-free addresses stay /health; P0-6 chunk 3 added auth and profile,
    # chunk 4 the public catalogue.
    spec = client.get("/openapi.json").json()
    methods = {path: set(ops) for path, ops in spec["paths"].items()}
    assert methods == {
        "/": {"get"},
        "/health": {"get"},
        "/auth/sign-up": {"post"},
        "/auth/sign-in": {"post"},
        "/users/profile": {"get", "put", "delete"},
        "/artists": {"get"},
        "/artists/featured": {"get"},
        "/artists/{artist_id}": {"get"},
        "/artworks": {"get"},
        "/artworks/{artwork_id}": {"get"},
        "/editorials": {"get"},
        "/editorials/{editorial_id}": {"get"},
        "/masterclasses": {"get"},
        "/services": {"get"},
        "/artwork-enquiries": {"post"},
        "/service-enquiries": {"post"},
        "/masterclass-enquiries": {"post"},
    }


# --- the connection, against the throwaway database -------------------------


def test_endpoint_gets_a_working_connection_with_dict_rows(database):
    with TestClient(make_test_app()) as test_client:
        assert test_client.get("/one").json() == {"one": 1}


def test_pool_is_reused_across_requests(database):
    with TestClient(make_test_app()) as test_client:
        test_client.get("/one")
        first_pool = app_db._pool
        test_client.get("/one")
        assert app_db._pool is first_pool


def test_request_changes_are_saved_when_it_succeeds(database, db):
    with TestClient(make_test_app()) as test_client:
        assert test_client.post("/artists/SAVED1").status_code == 200
    try:
        row = db.execute("SELECT id FROM artists WHERE id = 'SAVED1'").fetchone()
        assert row == {"id": "SAVED1"}
    finally:
        db.execute("DELETE FROM artists WHERE id = 'SAVED1'")
        db.commit()


def test_request_changes_are_undone_when_it_fails(database, db):
    with TestClient(make_test_app(), raise_server_exceptions=False) as test_client:
        assert test_client.post("/artists/UNDONE1/then-fail").status_code == 500
    assert db.execute("SELECT id FROM artists WHERE id = 'UNDONE1'").fetchone() is None


def test_a_failed_save_is_reported_before_the_answer_is_sent(database, db):
    # The save must happen before the answer goes out, so a failed save gives
    # the visitor an error instead of a false "saved", and keeps nothing.
    with TestClient(make_test_app(), raise_server_exceptions=False) as test_client:
        response = test_client.post("/artists/SAVEFAIL1/fail-at-save")
    assert response.status_code == 500
    assert db.execute("SELECT id FROM artists WHERE id = 'SAVEFAIL1'").fetchone() is None


def test_stopping_the_app_closes_the_pool(database):
    app_db.get_pool()
    assert app_db._pool is not None
    with TestClient(app):
        pass  # leaving the block stops the app
    assert app_db._pool is None


def test_wrong_address_fails_with_a_database_error(monkeypatch):
    app_db.close_pool()
    # Port 1 on this machine: nothing listens there, so connecting fails fast.
    monkeypatch.setenv("DATABASE_URL", "postgresql://nobody@127.0.0.1:1/none?connect_timeout=1")
    monkeypatch.setattr(app_db, "POOL_TIMEOUT", 2)
    try:
        with pytest.raises(Exception):
            with TestClient(make_test_app()) as test_client:
                test_client.get("/one")
    finally:
        app_db.close_pool()


# --- the test database itself ------------------------------------------------


def test_every_migration_is_applied(db):
    names = [r["name"] for r in db.execute("SELECT name FROM schema_migrations ORDER BY name")]
    assert names[0].startswith("0001_")
    assert "0006_text_ids.sql" in names


def test_test_database_has_the_tables_the_endpoints_will_read(db):
    tables = {
        r["table_name"]
        for r in db.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'"
        )
    }
    for table in ("users", "artists", "artworks", "artwork_images", "listings",
                  "editorials", "masterclasses", "services", "media_articles",
                  "artwork_enquiries", "service_enquiries", "masterclass_enquiries"):
        assert table in tables


def test_ids_are_text_so_old_ids_like_cc09_fit(db):
    id_types = {
        r["table_name"]: r["data_type"]
        for r in db.execute(
            "SELECT table_name, data_type FROM information_schema.columns "
            "WHERE table_schema = 'public' AND column_name = 'id' "
            "AND table_name IN ('users', 'artists', 'artworks')"
        )
    }
    assert id_types == {"users": "text", "artists": "text", "artworks": "text"}
    db.execute("INSERT INTO artists (id, name_en) VALUES ('CC09', 'Test artist')")
    assert db.execute("SELECT id FROM artists WHERE id = 'CC09'").fetchone() == {"id": "CC09"}


def test_test_database_has_pgvector(db):
    row = db.execute("SELECT extname FROM pg_extension WHERE extname = 'vector'").fetchone()
    assert row == {"extname": "vector"}


def test_direct_test_connection_rolls_back(test_db_url):
    with psycopg.connect(test_db_url) as conn:
        conn.execute("INSERT INTO artists (id, name_en) VALUES ('GONE1', 'Test artist')")
        conn.rollback()
        assert conn.execute("SELECT 1 FROM artists WHERE id = 'GONE1'").fetchone() is None
