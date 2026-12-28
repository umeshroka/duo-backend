"""Editorials, masterclasses and services answer like Express, from the new tables.

The expected fields are those of today's Prisma models (prisma/schema.prisma),
which Express sends as they are. All the content here is made up.
"""

import psycopg
import pytest
from fastapi.testclient import TestClient

from app import db as app_db
from app.main import app

OLD_EDITORIAL = {
    "id": "e1", "title": "Older", "content": "Long text", "author": "A Writer",
    "imageUrl": "https://img.example/e1.jpg", "tags": ["ink", "history"],
    "publishedAt": "2025-01-05T01:02:03.456Z", "createdAt": "2025-03-01T00:00:00.000Z",
}
NEW_EDITORIAL = {
    "id": "e2", "title": "Newer", "content": "More text", "author": "A Writer",
    "imageUrl": "https://img.example/e2.jpg", "tags": [],
    "publishedAt": "2025-02-05T00:00:00.000Z", "createdAt": "2025-01-01T00:00:00.000Z",
}
OLD_CLASS = {
    "id": "m1", "title": "Brush basics", "description": "Hold a brush",
    "imageUrl": "https://img.example/m1.jpg", "createdAt": "2025-01-01T00:00:00.000Z",
}
NEW_CLASS = {
    "id": "m2", "title": "Seals", "description": "Carve a seal",
    "imageUrl": None, "createdAt": "2025-02-01T00:00:00.000Z",
}
OLD_SERVICE = {
    "id": "s2", "title": "Repair", "description": "Mend a scroll", "type": "Restoration",
    "imageUrl": None, "createdAt": "2025-01-01T00:00:00.000Z",
}
NEW_SERVICE = {
    "id": "s1", "title": "Made for you", "description": "Order a work", "type": "Commission",
    "imageUrl": "https://img.example/s1.jpg", "createdAt": "2025-02-01T00:00:00.000Z",
}


@pytest.fixture
def api(database, db):
    """The app on two made-up rows of each kind, inserted in the "wrong" order."""
    for row in (OLD_EDITORIAL, NEW_EDITORIAL):
        db.execute(
            "INSERT INTO editorials (id, title, content, image_url, author, tags, published_at,"
            " created_at) VALUES (%(id)s, %(title)s, %(content)s, %(imageUrl)s, %(author)s,"
            " %(tags)s, %(publishedAt)s, %(createdAt)s)",
            row,
        )
    for row in (OLD_CLASS, NEW_CLASS):
        db.execute(
            "INSERT INTO masterclasses (id, title, description, image_url, created_at)"
            " VALUES (%(id)s, %(title)s, %(description)s, %(imageUrl)s, %(createdAt)s)",
            row,
        )
    for row in (NEW_SERVICE, OLD_SERVICE):
        db.execute(
            "INSERT INTO services (id, title, description, image_url, type, created_at) VALUES"
            " (%(id)s, %(title)s, %(description)s, %(imageUrl)s, %(type)s, %(createdAt)s)",
            row,
        )
    db.commit()
    with TestClient(app) as test_client:
        yield test_client
    db.rollback()
    db.execute("TRUNCATE editorials, masterclasses, services CASCADE")
    db.commit()


def test_editorials_come_most_recently_published_first(api):
    # e2 was created first but published last, so this also proves which date decides.
    response = api.get("/editorials")
    assert (response.status_code, response.json()) == (200, [NEW_EDITORIAL, OLD_EDITORIAL])


def test_editorial_by_id(api):
    response = api.get("/editorials/e1")
    assert (response.status_code, response.json()) == (200, OLD_EDITORIAL)


def test_unknown_editorial_is_404(api):
    response = api.get("/editorials/nope")
    assert (response.status_code, response.json()) == (404, {"error": "Editorial not found"})


def test_masterclasses_come_newest_first(api):
    response = api.get("/masterclasses")
    assert (response.status_code, response.json()) == (200, [NEW_CLASS, OLD_CLASS])


def test_services_come_oldest_first(api):
    response = api.get("/services")
    assert (response.status_code, response.json()) == (200, [OLD_SERVICE, NEW_SERVICE])


@pytest.mark.parametrize("address", ["/editorials", "/masterclasses", "/services"])
def test_nothing_in_the_table_gives_an_empty_list(api, db, address):
    db.execute("TRUNCATE editorials, masterclasses, services CASCADE")
    db.commit()
    response = api.get(address)
    assert (response.status_code, response.json()) == (200, [])


@pytest.mark.parametrize(
    "address, message",
    [
        ("/editorials", "Failed to fetch editorials"),
        ("/editorials/e1", "Failed to fetch editorial"),
        ("/masterclasses", "Failed to fetch masterclasses"),
        ("/services", "Failed to fetch services"),
    ],
)
def test_database_error_gives_expresss_500_message(client, address, message):
    class BrokenConnection:
        def execute(self, *args):
            raise psycopg.OperationalError("made-up failure")

    app.dependency_overrides[app_db.get_db] = BrokenConnection
    try:
        response = client.get(address)
    finally:
        app.dependency_overrides.clear()
    assert (response.status_code, response.json()) == (500, {"error": message})
