import uuid

import pytest
from psycopg import errors

from test_0001_catalogue_core import add_artist, add_artwork, must_fail

BCRYPT_HASH = "$2b$12$abcdefghijklmnopqrstuuJ7Q1p8oVv0nq3mP6Hk9xYz8W2rT4sCe"


def _insert(db, table, cols):
    names = ", ".join(cols)
    marks = ", ".join(["%s"] * len(cols))
    return db.execute(
        f"INSERT INTO {table} ({names}) VALUES ({marks}) RETURNING id",
        list(cols.values()),
    ).fetchone()[0]


def add_user(db, email="buyer@example.test", **extra):
    return _insert(db, "users", {"email": email, "hashed_password": BCRYPT_HASH, **extra})


def add_seller(db, **extra):
    return _insert(db, "sellers", {"name": "Test Shop", **extra})


def add_listing(db, artwork_id, seller_id, **extra):
    return _insert(db, "listings", {"artwork_id": artwork_id, "seller_id": seller_id, **extra})


def enquiry(user_id, **extra):
    return {"user_id": user_id, "subject": "Hello", "message": "Is it available?", **extra}


@pytest.fixture
def work(db):
    return add_artwork(db, add_artist(db))


@pytest.fixture
def seller(db):
    return add_seller(db)


@pytest.fixture
def user(db):
    return add_user(db)


# --- schema ----------------------------------------------------------------


def test_marketplace_tables_exist(db):
    names = {
        r[0]
        for r in db.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'"
        )
    }
    assert {
        "users",
        "sellers",
        "listings",
        "artwork_enquiries",
        "service_enquiries",
        "masterclass_enquiries",
    } <= names


def test_public_views_are_exactly_the_expected_set(db):
    views = {
        r[0]
        for r in db.execute(
            "SELECT table_name FROM information_schema.views WHERE table_schema = 'public'"
        )
    }
    assert views == {"public_artworks", "public_artwork_images", "public_listings"}


# --- users -------------------------------------------------------------------


def test_user_keeps_bcrypt_hash_verbatim(db):
    user_id = add_user(db, first_name="Ada", last_name="Tan", phone_number="+65 0000 0000")
    row = db.execute(
        "SELECT hashed_password, first_name, last_name, phone_number, created_at"
        " FROM users WHERE id = %s",
        (user_id,),
    ).fetchone()
    assert row[0] == BCRYPT_HASH
    assert row[1:4] == ("Ada", "Tan", "+65 0000 0000")
    assert row[4] is not None


def test_user_email_unique(db, user):
    must_fail(db, errors.UniqueViolation, "INSERT INTO users (email, hashed_password) VALUES ('buyer@example.test', 'x')")


@pytest.mark.parametrize("column", ["email", "hashed_password"])
def test_user_required_fields(db, column):
    cols = {"email": "x@example.test", "hashed_password": "x"}
    del cols[column]
    names = ", ".join(cols)
    must_fail(db, errors.NotNullViolation, f"INSERT INTO users ({names}) VALUES (%s)", list(cols.values()))


# --- sellers -----------------------------------------------------------------


def test_seller_defaults_to_no_data_rights(db, seller):
    row = db.execute(
        "SELECT data_rights_agreed, data_rights_agreed_on FROM sellers WHERE id = %s", (seller,)
    ).fetchone()
    assert row == (False, None)


def test_seller_agreement_must_be_dated(db):
    add_seller(db, data_rights_agreed=True, data_rights_agreed_on="2026-12-01")
    must_fail(db, errors.CheckViolation, "INSERT INTO sellers (name, data_rights_agreed) VALUES ('S', true)")
    must_fail(
        db,
        errors.CheckViolation,
        "INSERT INTO sellers (name, data_rights_agreed_on) VALUES ('S', '2026-12-01')",
    )


def test_seller_requires_name(db):
    must_fail(db, errors.NotNullViolation, "INSERT INTO sellers (contact) VALUES ('x')")


# --- listings ----------------------------------------------------------------


def test_listing_defaults(db, work, seller):
    listing = add_listing(db, work, seller)
    row = db.execute(
        "SELECT status, asking_price, currency FROM listings WHERE id = %s", (listing,)
    ).fetchone()
    assert row == ("active", None, None)


def test_listing_price_needs_iso_currency(db, work, seller):
    add_listing(db, work, seller, asking_price=1200, currency="SGD")
    other = add_artwork(db, add_artist(db, "Other"))
    sql = "INSERT INTO listings (artwork_id, seller_id, asking_price, currency) VALUES (%s, %s, %s, %s)"
    must_fail(db, errors.CheckViolation, sql, (other, seller, 100, None))
    must_fail(db, errors.CheckViolation, sql, (other, seller, 100, "sgd"))
    must_fail(db, errors.CheckViolation, sql, (other, seller, -1, "SGD"))


def test_listing_status_checked(db, work, seller):
    must_fail(
        db,
        errors.CheckViolation,
        "INSERT INTO listings (artwork_id, seller_id, status) VALUES (%s, %s, 'gone')",
        (work, seller),
    )


@pytest.mark.parametrize("column", ["artwork_id", "seller_id"])
def test_listing_requires_artwork_and_seller(db, work, seller, column):
    cols = {"artwork_id": work, "seller_id": seller}
    del cols[column]
    names = ", ".join(cols)
    must_fail(db, errors.NotNullViolation, f"INSERT INTO listings ({names}) VALUES (%s)", list(cols.values()))


def test_one_open_listing_per_work(db, work, seller):
    first = add_listing(db, work, seller)
    must_fail(
        db,
        errors.UniqueViolation,
        "INSERT INTO listings (artwork_id, seller_id, status) VALUES (%s, %s, 'reserved')",
        (work, seller),
    )
    db.execute("UPDATE listings SET status = 'sold' WHERE id = %s", (first,))
    add_listing(db, work, seller)  # relisting after a sale is allowed


def test_listed_work_and_listing_seller_cannot_be_deleted(db, work, seller):
    add_listing(db, work, seller)
    must_fail(db, errors.ForeignKeyViolation, "DELETE FROM artworks WHERE id = %s", (work,))
    must_fail(db, errors.ForeignKeyViolation, "DELETE FROM sellers WHERE id = %s", (seller,))


def test_public_listings_hide_training_only_works(db, seller):
    artist = add_artist(db)
    shown = add_listing(db, add_artwork(db, artist, "display"), seller)
    add_listing(db, add_artwork(db, artist, "training_only"), seller)
    assert {r[0] for r in db.execute("SELECT id FROM public_listings")} == {shown}


def test_public_listings_columns_exclude_seller_details(db):
    cols = {
        r[0]
        for r in db.execute(
            "SELECT column_name FROM information_schema.columns WHERE table_name = 'public_listings'"
        )
    }
    assert cols == {
        "id", "artwork_id", "seller_id", "asking_price", "currency", "status",
        "created_at", "updated_at",
    }


# --- enquiries ---------------------------------------------------------------


def test_artwork_enquiry_round_trip(db, user, work):
    eid = _insert(db, "artwork_enquiries", enquiry(user, artwork_id=work))
    row = db.execute(
        "SELECT subject, message, created_at, updated_at FROM artwork_enquiries WHERE id = %s",
        (eid,),
    ).fetchone()
    assert row[:2] == ("Hello", "Is it available?")
    assert row[2] is not None and row[3] is not None


def test_service_and_masterclass_enquiries(db, user):
    # services and masterclasses come from 0004, which adds these foreign keys.
    service = _insert(db, "services", {"title": "t", "description": "d", "type": "Appraisal"})
    masterclass = _insert(db, "masterclasses", {"title": "t", "description": "d"})
    _insert(db, "service_enquiries", enquiry(user, service_id=service))
    _insert(
        db,
        "masterclass_enquiries",
        enquiry(user, masterclass_id=masterclass, selected_type="Group"),
    )


@pytest.mark.parametrize(
    "table, extra, missing",
    [
        ("artwork_enquiries", {"artwork_id": None}, "artwork_id"),
        ("service_enquiries", {"service_id": None}, "service_id"),
        ("masterclass_enquiries", {"masterclass_id": None, "selected_type": "x"}, "masterclass_id"),
        ("masterclass_enquiries", {"masterclass_id": None, "selected_type": None}, "selected_type"),
        ("artwork_enquiries", {"artwork_id": None}, "subject"),
        ("artwork_enquiries", {"artwork_id": None}, "message"),
    ],
)
def test_enquiry_required_fields(db, user, work, table, extra, missing):
    target = {
        "artwork_id": work,
        "service_id": uuid.uuid4(),
        "masterclass_id": uuid.uuid4(),
        "selected_type": "x",
    }
    cols = enquiry(user, **{k: target[k] for k in extra})
    del cols[missing]
    names = ", ".join(cols)
    marks = ", ".join(["%s"] * len(cols))
    must_fail(db, errors.NotNullViolation, f"INSERT INTO {table} ({names}) VALUES ({marks})", list(cols.values()))


def test_enquiry_needs_existing_user_and_work(db, user, work):
    sql = "INSERT INTO artwork_enquiries (user_id, artwork_id, subject, message) VALUES (%s, %s, 's', 'm')"
    must_fail(db, errors.ForeignKeyViolation, sql, (uuid.uuid4(), work))
    must_fail(db, errors.ForeignKeyViolation, sql, (user, uuid.uuid4()))


def test_user_and_work_with_enquiries_cannot_be_deleted(db, user, work):
    _insert(db, "artwork_enquiries", enquiry(user, artwork_id=work))
    must_fail(db, errors.ForeignKeyViolation, "DELETE FROM users WHERE id = %s", (user,))
    must_fail(db, errors.ForeignKeyViolation, "DELETE FROM artworks WHERE id = %s", (work,))
