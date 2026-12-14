import uuid

import pytest
from psycopg import errors

from test_0001_catalogue_core import add_artist, must_fail
from test_0003_marketplace import _insert, add_user, enquiry

SERVICE_TYPES = ["Commission", "Consultation", "Authentication", "Appraisal", "Restoration"]


def add_editorial(db, **extra):
    cols = {"title": "On brushwork", "content": "Text", "image_url": "https://example.test/e.jpg",
            "author": "Staff", **extra}
    return _insert(db, "editorials", cols)


def add_masterclass(db, **extra):
    return _insert(db, "masterclasses", {"title": "Running script", "description": "Basics", **extra})


def add_service(db, type="Appraisal", **extra):
    return _insert(db, "services", {"title": "Appraisal", "description": "Text", "type": type, **extra})


def add_media_article(db, artist_id, **extra):
    return _insert(db, "media_articles", {"artist_id": artist_id, **extra})


def nullability(db, table):
    return {
        r[0]: r[1]
        for r in db.execute(
            "SELECT column_name, is_nullable FROM information_schema.columns"
            " WHERE table_schema = 'public' AND table_name = %s",
            (table,),
        )
    }


@pytest.fixture
def user(db):
    return add_user(db)


# --- schema ----------------------------------------------------------------


def test_content_tables_exist(db):
    names = {
        r[0]
        for r in db.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'"
        )
    }
    assert {"editorials", "masterclasses", "services", "media_articles"} <= names


@pytest.mark.parametrize(
    "table, expected",
    [
        ("editorials", {
            "id": "NO", "title": "NO", "content": "NO", "image_url": "NO", "author": "NO",
            "tags": "NO", "published_at": "NO", "created_at": "NO"}),
        ("masterclasses", {
            "id": "NO", "title": "NO", "description": "NO", "image_url": "YES", "created_at": "NO"}),
        ("services", {
            "id": "NO", "title": "NO", "description": "NO", "image_url": "YES", "type": "NO",
            "created_at": "NO"}),
        ("media_articles", {
            "id": "NO", "artist_id": "NO", "title": "YES", "source": "YES", "url": "YES",
            "image_url": "YES", "content": "YES", "date": "YES", "created_at": "NO"}),
    ],
)
def test_columns_match_todays_models(db, table, expected):
    """Same fields and nullability as today's Prisma models, in snake_case."""
    assert nullability(db, table) == expected


# --- editorials --------------------------------------------------------------


def test_editorial_defaults(db):
    eid = add_editorial(db)
    row = db.execute(
        "SELECT tags, published_at, created_at FROM editorials WHERE id = %s", (eid,)
    ).fetchone()
    assert row[0] == []
    assert row[1] is not None and row[2] is not None


def test_editorial_keeps_tags_and_publish_date(db):
    eid = add_editorial(db, tags=["seal script", "history"], published_at="2025-03-01T00:00:00Z")
    row = db.execute("SELECT tags, published_at::date FROM editorials WHERE id = %s", (eid,)).fetchone()
    assert row[0] == ["seal script", "history"]
    assert str(row[1]) == "2025-03-01"


@pytest.mark.parametrize("column", ["title", "content", "image_url", "author"])
def test_editorial_required_fields(db, column):
    cols = {"title": "t", "content": "c", "image_url": "u", "author": "a"}
    del cols[column]
    names = ", ".join(cols)
    marks = ", ".join(["%s"] * len(cols))
    must_fail(db, errors.NotNullViolation, f"INSERT INTO editorials ({names}) VALUES ({marks})",
              list(cols.values()))


# --- masterclasses and services ----------------------------------------------


def test_masterclass_image_optional(db):
    mid = add_masterclass(db)
    assert db.execute("SELECT image_url FROM masterclasses WHERE id = %s", (mid,)).fetchone() == (None,)


@pytest.mark.parametrize("column", ["title", "description"])
def test_masterclass_required_fields(db, column):
    cols = {"title": "t", "description": "d"}
    del cols[column]
    names = ", ".join(cols)
    must_fail(db, errors.NotNullViolation, f"INSERT INTO masterclasses ({names}) VALUES (%s)",
              list(cols.values()))


@pytest.mark.parametrize("service_type", SERVICE_TYPES)
def test_service_accepts_todays_types(db, service_type):
    add_service(db, type=service_type)


@pytest.mark.parametrize("bad", ["appraisal", "Valuation", ""])
def test_service_rejects_other_types(db, bad):
    must_fail(db, errors.CheckViolation,
              "INSERT INTO services (title, description, type) VALUES ('t', 'd', %s)", (bad,))


@pytest.mark.parametrize("column", ["title", "description", "type"])
def test_service_required_fields(db, column):
    cols = {"title": "t", "description": "d", "type": "Commission"}
    del cols[column]
    names = ", ".join(cols)
    marks = ", ".join(["%s"] * len(cols))
    must_fail(db, errors.NotNullViolation, f"INSERT INTO services ({names}) VALUES ({marks})",
              list(cols.values()))


# --- media_articles ----------------------------------------------------------


def test_media_article_only_artist_required(db):
    aid = add_media_article(db, add_artist(db))
    row = db.execute(
        "SELECT title, source, url, image_url, content, date FROM media_articles WHERE id = %s", (aid,)
    ).fetchone()
    assert row == (None,) * 6


def test_media_article_needs_existing_artist(db):
    must_fail(db, errors.NotNullViolation, "INSERT INTO media_articles (title) VALUES ('t')")
    must_fail(db, errors.ForeignKeyViolation,
              "INSERT INTO media_articles (artist_id) VALUES (%s)", (uuid.uuid4(),))


def test_artist_with_media_articles_cannot_be_deleted(db):
    artist = add_artist(db)
    add_media_article(db, artist, title="Profile", source="The Straits Times")
    must_fail(db, errors.ForeignKeyViolation, "DELETE FROM artists WHERE id = %s", (artist,))


# --- foreign keys deferred from 0003 -----------------------------------------


def test_service_enquiry_needs_existing_service(db, user):
    _insert(db, "service_enquiries", enquiry(user, service_id=add_service(db)))
    must_fail(
        db,
        errors.ForeignKeyViolation,
        "INSERT INTO service_enquiries (user_id, service_id, subject, message) VALUES (%s, %s, 's', 'm')",
        (user, uuid.uuid4()),
    )


def test_masterclass_enquiry_needs_existing_masterclass(db, user):
    _insert(db, "masterclass_enquiries",
            enquiry(user, masterclass_id=add_masterclass(db), selected_type="Group"))
    must_fail(
        db,
        errors.ForeignKeyViolation,
        "INSERT INTO masterclass_enquiries (user_id, masterclass_id, subject, message, selected_type)"
        " VALUES (%s, %s, 's', 'm', 'Group')",
        (user, uuid.uuid4()),
    )


def test_service_and_masterclass_with_enquiries_cannot_be_deleted(db, user):
    service = add_service(db)
    masterclass = add_masterclass(db)
    _insert(db, "service_enquiries", enquiry(user, service_id=service))
    _insert(db, "masterclass_enquiries", enquiry(user, masterclass_id=masterclass, selected_type="Private"))
    must_fail(db, errors.ForeignKeyViolation, "DELETE FROM services WHERE id = %s", (service,))
    must_fail(db, errors.ForeignKeyViolation, "DELETE FROM masterclasses WHERE id = %s", (masterclass,))
