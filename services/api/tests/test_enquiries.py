"""The three enquiry addresses answer like Express and save the enquiry.

Each answer is compared with controllers/artworkEnquiry.js, serviceEnquiry.js
and masterclassEnquiry.js. All people, works and messages are made up.
"""

import pytest
from fastapi.testclient import TestClient

from app import db as app_db
from app.main import app
from app.security import create_token
from test_security import TEST_SECRET

USER = {"id": "7", "email": "visitor@example.com"}
TEXT = {"subject": "A question", "message": "Is this available?"}

# For each address: a good body, its table, and the words Express uses.
KINDS = {
    "artwork": {
        "body": {**TEXT, "artworkId": "CC09"},
        "id_field": "artworkId",
        "saved": {"artwork_id": "CC09"},
        "required": "Subject, message, and artwork ID are required",
    },
    "service": {
        "body": {**TEXT, "serviceId": "s1"},
        "id_field": "serviceId",
        "saved": {"service_id": "s1"},
        "required": "Subject, message, and service ID are required",
    },
    "masterclass": {
        "body": {**TEXT, "masterclassId": "m1", "selectedType": "Group"},
        "id_field": "masterclassId",
        "saved": {"masterclass_id": "m1", "selected_type": "Group"},
        "required": "Subject, message, masterclass ID, and selected type are required",
    },
}
every_kind = pytest.mark.parametrize("kind", KINDS)


@pytest.fixture
def api(database, db, monkeypatch):
    """The app with one user, one service, one masterclass and two works, none with a price."""
    monkeypatch.setenv("JWT_SECRET", TEST_SECRET)
    db.execute(
        "INSERT INTO users (id, email, hashed_password) VALUES ('7', 'visitor@example.com', 'x')"
    )
    db.execute(
        "INSERT INTO artworks (id, title_en, source, usage_rights) VALUES"
        " ('CC09', 'Shown, no price', 'marketplace', 'display'),"
        " ('T1', 'Never shown', 'marketplace', 'training_only')"
    )
    db.execute(
        "INSERT INTO services (id, title, description, type)"
        " VALUES ('s1', 'Repair', 'Mend a scroll', 'Restoration')"
    )
    db.execute(
        "INSERT INTO masterclasses (id, title, description) VALUES ('m1', 'Seals', 'Carve one')"
    )
    db.commit()
    with TestClient(app) as test_client:
        yield test_client
    db.rollback()
    db.execute("TRUNCATE users, artworks, services, masterclasses CASCADE")
    db.commit()


def send(api, kind, body, user=USER):
    headers = {"Authorization": f"Bearer {create_token(user)}"}
    return api.post(f"/{kind}-enquiries", json=body, headers=headers)


def saved(db, kind):
    return db.execute(f"SELECT * FROM {kind}_enquiries").fetchall()


@every_kind
def test_enquiry_is_saved_under_the_signed_in_user(api, db, kind):
    # For the artwork this also proves a work with no listing can be enquired about.
    # A userId in the body must not let someone write as another person.
    response = send(api, kind, {**KINDS[kind]["body"], "userId": "someone-else"})
    assert response.status_code == 201
    [row] = saved(db, kind)
    assert response.json() == {
        "success": True,
        "message": f"Your {kind} enquiry has been submitted successfully.",
        "enquiryId": row["id"],
    }
    expected = {"user_id": "7", **TEXT, **KINDS[kind]["saved"]}
    assert {column: row[column] for column in expected} == expected


def test_work_with_a_listing_but_no_price_can_be_enquired_about(api, db):
    db.execute("INSERT INTO sellers (id, name) VALUES ('seller', 'A made-up seller')")
    db.execute(
        "INSERT INTO listings (artwork_id, seller_id, status) VALUES ('CC09', 'seller', 'active')"
    )
    db.commit()
    try:
        assert send(api, "artwork", KINDS["artwork"]["body"]).status_code == 201
    finally:
        db.execute("TRUNCATE sellers CASCADE")
        db.commit()


@every_kind
@pytest.mark.parametrize("empty", ["missing", "", None])
def test_every_field_is_required(api, db, kind, empty):
    good = KINDS[kind]["body"]
    for field in good:
        body = {name: value for name, value in good.items() if name != field}
        if empty != "missing":
            body[field] = empty
        response = send(api, kind, body)
        assert (response.status_code, response.json()) == (400, {"error": KINDS[kind]["required"]})
    assert saved(db, kind) == []


@every_kind
def test_unknown_id_answers_404(api, db, kind):
    response = send(api, kind, {**KINDS[kind]["body"], KINDS[kind]["id_field"]: "nope"})
    assert (response.status_code, response.json()) == (
        404, {"error": f"{kind.capitalize()} not found"},
    )
    assert saved(db, kind) == []


def test_training_only_work_answers_404(api, db):
    # The same answer as an unknown work, so nobody learns that it exists.
    response = send(api, "artwork", {**TEXT, "artworkId": "T1"})
    assert (response.status_code, response.json()) == (404, {"error": "Artwork not found"})
    assert saved(db, "artwork") == []


@pytest.mark.parametrize("wrong", ["Private", "group", ["Group"]])
def test_masterclass_type_must_be_one_of_three(api, db, wrong):
    response = send(api, "masterclass", {**KINDS["masterclass"]["body"], "selectedType": wrong})
    assert (response.status_code, response.json()) == (
        400, {"error": "Invalid type. Must be one of: Individual, Group, Corporate"},
    )
    assert saved(db, "masterclass") == []


def test_unknown_masterclass_is_reported_before_a_wrong_type(api):
    body = {**TEXT, "masterclassId": "nope", "selectedType": "Private"}
    assert send(api, "masterclass", body).status_code == 404


@every_kind
@pytest.mark.parametrize("field", ["subject", "message", "id"])
def test_a_number_instead_of_text_answers_500_like_express(api, db, kind, field):
    field = KINDS[kind]["id_field"] if field == "id" else field
    response = send(api, kind, {**KINDS[kind]["body"], field: 5})
    assert (response.status_code, response.json()) == (
        500, {"error": f"Failed to create {kind} enquiry"},
    )
    assert saved(db, kind) == []


@every_kind
def test_deleted_user_answers_500_and_saves_nothing(api, db, kind):
    # Their token still works for up to 7 days, but the database refuses the row.
    response = send(api, kind, KINDS[kind]["body"], user={**USER, "id": "gone"})
    assert (response.status_code, response.json()) == (
        500, {"error": f"Failed to create {kind} enquiry"},
    )
    assert saved(db, kind) == []


@every_kind
def test_no_valid_token_answers_401_even_without_a_database(monkeypatch, kind):
    app_db.close_pool()
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("JWT_SECRET", TEST_SECRET)
    with TestClient(app) as test_client:
        for headers in ({}, {"Authorization": "Bearer nonsense"}):
            response = test_client.post(
                f"/{kind}-enquiries", json=KINDS[kind]["body"], headers=headers
            )
            assert (response.status_code, response.json()) == (401, {"error": "Invalid token."})
