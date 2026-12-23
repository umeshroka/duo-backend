"""The sign-up, sign-in and profile addresses answer exactly like Express.

Each answer (status code and body) is compared with what controllers/auth.js
and controllers/users.js send. Everything runs against the throwaway test
database with a made-up JWT_SECRET; no real users or credentials.
"""

from datetime import datetime, timezone

import jwt
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.routers.users import js_date
from app.security import read_token
from test_security import EXPRESS_HASH, PASSWORD, TEST_SECRET

NEW_USER = {
    "email": "new.user@example.com",
    "password": "a made-up password",
    "firstName": "New",
    "lastName": "User",
    "phoneNumber": "+65 1111 1111",
}


@pytest.fixture
def api(database, db, monkeypatch):
    """The real app on the test database, emptied of users after each test."""
    monkeypatch.setenv("JWT_SECRET", TEST_SECRET)
    with TestClient(app) as test_client:
        yield test_client
    db.execute(
        "TRUNCATE artwork_enquiries, service_enquiries, masterclass_enquiries, users"
    )
    db.commit()


@pytest.fixture
def express_user(db):
    """A user copied over from Express: the old ID and the old bcrypt hash."""
    db.execute(
        "INSERT INTO users (id, email, hashed_password, first_name, last_name, phone_number,"
        " created_at) VALUES ('7', 'old.user@example.com', %s, 'Old', 'User', NULL,"
        " '2025-03-04 05:06:07.891234+00')",
        (EXPRESS_HASH,),
    )
    db.commit()
    return {"id": "7", "email": "old.user@example.com"}


def sign_in(api, email, password):
    return api.post("/auth/sign-in", json={"email": email, "password": password})


def auth_header(token):
    return {"Authorization": f"Bearer {token}"}


# --- POST /auth/sign-up --------------------------------------------------------


def test_sign_up_answers_201_with_token_and_user(api, db):
    response = api.post("/auth/sign-up", json=NEW_USER)
    assert response.status_code == 201
    body = response.json()
    assert set(body) == {"token", "user"}
    user_id = body["user"]["id"]
    assert body["user"] == {
        "id": user_id, "email": "new.user@example.com", "firstName": "New", "lastName": "User",
    }
    assert read_token(body["token"]) == {
        "userId": user_id, "email": "new.user@example.com", "firstName": "New",
        "lastName": "User", "phoneNumber": "+65 1111 1111",
    }
    row = db.execute("SELECT hashed_password FROM users WHERE id = %s", (user_id,)).fetchone()
    assert row["hashed_password"].startswith("$2b$12$")
    assert row["hashed_password"] != NEW_USER["password"]


def test_sign_up_with_only_email_and_password(api):
    response = api.post("/auth/sign-up", json={"email": "a@example.com", "password": "pw"})
    assert response.status_code == 201
    assert response.json()["user"]["firstName"] is None


def test_sign_up_twice_answers_409(api):
    api.post("/auth/sign-up", json=NEW_USER)
    response = api.post("/auth/sign-up", json=NEW_USER)
    assert response.status_code == 409
    assert response.json() == {"error": "Email already registered"}


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"email": "x@example.com"},
        {"password": "pw"},
        {"email": "x@example.com", "password": 123},
        {"email": "x@example.com", "password": "pw", "firstName": 5},
    ],
    ids=["empty", "no-password", "no-email", "number-password", "number-name"],
)
def test_sign_up_with_bad_fields_answers_500_like_express(api, db, body):
    response = api.post("/auth/sign-up", json=body)
    assert response.status_code == 500
    assert response.json() == {"error": "Failed to create account"}
    assert db.execute("SELECT count(*) AS n FROM users").fetchone() == {"n": 0}


def test_sign_up_without_jwt_secret_keeps_no_user(api, db, monkeypatch):
    monkeypatch.delenv("JWT_SECRET")
    response = api.post("/auth/sign-up", json=NEW_USER)
    assert response.status_code == 500
    assert response.json() == {"error": "Failed to create account"}
    assert db.execute("SELECT count(*) AS n FROM users").fetchone() == {"n": 0}


def test_broken_json_answers_400(api):
    response = api.post(
        "/auth/sign-up", content=b"{not json", headers={"Content-Type": "application/json"}
    )
    assert response.status_code == 400


# --- POST /auth/sign-in --------------------------------------------------------


def test_existing_express_user_can_sign_in_with_old_password(api, express_user):
    response = sign_in(api, "old.user@example.com", PASSWORD)
    assert response.status_code == 200
    body = response.json()
    assert body["user"] == {
        "id": "7", "email": "old.user@example.com", "firstName": "Old", "lastName": "User",
    }
    assert read_token(body["token"])["userId"] == "7"


def test_sign_in_token_is_the_express_shape(api, express_user):
    token = sign_in(api, "old.user@example.com", PASSWORD).json()["token"]
    claims = jwt.decode(token, TEST_SECRET, algorithms=["HS256"])
    assert set(claims) == {"payload", "iat", "exp"}
    assert claims["exp"] - claims["iat"] == 7 * 24 * 60 * 60
    assert claims["payload"]["phoneNumber"] is None


def test_new_user_can_sign_in(api):
    api.post("/auth/sign-up", json=NEW_USER)
    assert sign_in(api, NEW_USER["email"], NEW_USER["password"]).status_code == 200


@pytest.mark.parametrize(
    "email, password",
    [("old.user@example.com", "wrong password"), ("nobody@example.com", PASSWORD)],
    ids=["wrong-password", "unknown-email"],
)
def test_sign_in_refusals_answer_401(api, express_user, email, password):
    response = sign_in(api, email, password)
    assert response.status_code == 401
    assert response.json() == {"error": "Invalid credentials"}


@pytest.mark.parametrize(
    "body",
    [{}, {"email": "old.user@example.com"}],
    ids=["empty", "no-password"],
)
def test_sign_in_with_missing_fields_answers_500_like_express(api, express_user, body):
    response = api.post("/auth/sign-in", json=body)
    assert response.status_code == 500
    assert response.json() == {"error": "Authentication failed"}


# --- /users/profile ----------------------------------------------------------------


@pytest.fixture
def token(api, express_user):
    return sign_in(api, "old.user@example.com", PASSWORD).json()["token"]


def test_get_profile(api, token):
    response = api.get("/users/profile", headers=auth_header(token))
    assert response.status_code == 200
    assert response.json() == {
        "id": "7", "email": "old.user@example.com", "firstName": "Old", "lastName": "User",
        "phoneNumber": None, "createdAt": "2025-03-04T05:06:07.891Z",
    }


def test_dates_are_written_like_javascript():
    moment = datetime(2025, 3, 4, 5, 6, 7, 891999, tzinfo=timezone.utc)
    assert js_date(moment) == "2025-03-04T05:06:07.891Z"
    assert js_date(datetime(2025, 1, 1, tzinfo=timezone.utc)) == "2025-01-01T00:00:00.000Z"


@pytest.mark.parametrize("method", ["get", "put", "delete"])
def test_profile_needs_a_valid_token(api, method):
    response = getattr(api, method)("/users/profile", headers=auth_header("not-a-token"))
    assert response.status_code == 401
    assert response.json() == {"error": "Invalid token."}


def test_bad_token_answers_401_even_without_a_database(monkeypatch):
    # The token is checked first, as in Express; no database is touched.
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("JWT_SECRET", TEST_SECRET)
    with TestClient(app) as test_client:
        response = test_client.get("/users/profile", headers=auth_header("not-a-token"))
    assert response.status_code == 401
    assert response.json() == {"error": "Invalid token."}


def test_profile_without_jwt_secret_answers_401_like_express(api, token, monkeypatch):
    monkeypatch.delenv("JWT_SECRET")
    response = api.get("/users/profile", headers=auth_header(token))
    assert response.status_code == 401
    assert response.json() == {"error": "Invalid token."}


def test_get_profile_of_deleted_user_answers_404(api, token, db):
    db.execute("DELETE FROM users WHERE id = '7'")
    db.commit()
    response = api.get("/users/profile", headers=auth_header(token))
    assert response.status_code == 404
    assert response.json() == {"error": "User not found"}


def test_update_profile_changes_only_the_fields_sent(api, token, db):
    response = api.put(
        "/users/profile", headers=auth_header(token),
        json={"firstName": "Renamed", "phoneNumber": "+65 2222 2222", "email": "ignored@x.com"},
    )
    assert response.status_code == 200
    assert response.json() == {
        "id": "7", "email": "old.user@example.com", "firstName": "Renamed",
        "lastName": "User", "phoneNumber": "+65 2222 2222",
    }


def test_update_profile_null_clears_a_field(api, token):
    response = api.put("/users/profile", headers=auth_header(token), json={"lastName": None})
    assert response.status_code == 200
    assert response.json()["lastName"] is None


def test_update_profile_with_no_fields_returns_the_profile(api, token):
    response = api.put("/users/profile", headers=auth_header(token), json={})
    assert response.status_code == 200
    assert response.json()["firstName"] == "Old"


@pytest.mark.parametrize(
    "body",
    [{"id": "8"}, {"hashedPassword": "x"}, {"id": 1, "firstName": "A"}, {"hashedPassword": []}],
)
def test_update_profile_refuses_id_and_password_fields(api, token, db, body):
    response = api.put("/users/profile", headers=auth_header(token), json=body)
    assert response.status_code == 400
    assert response.json() == {"error": "Invalid fields in update request"}
    assert db.execute("SELECT first_name FROM users WHERE id = '7'").fetchone() == {
        "first_name": "Old"
    }


@pytest.mark.parametrize("body", [{"id": ""}, {"id": 0}, {"hashedPassword": None}])
def test_update_profile_allows_empty_id_and_password_fields_like_javascript(api, token, body):
    assert api.put("/users/profile", headers=auth_header(token), json=body).status_code == 200


def test_update_profile_with_a_number_answers_500(api, token):
    response = api.put("/users/profile", headers=auth_header(token), json={"firstName": 5})
    assert response.status_code == 500
    assert response.json() == {"error": "Failed to update user profile"}


def test_update_profile_of_deleted_user_answers_500_like_express(api, token, db):
    db.execute("DELETE FROM users WHERE id = '7'")
    db.commit()
    response = api.put("/users/profile", headers=auth_header(token), json={"firstName": "A"})
    assert response.status_code == 500
    assert response.json() == {"error": "Failed to update user profile"}


def _add_enquiries_for_user_7(db):
    db.execute(
        "INSERT INTO artworks (id, title_en, source, usage_rights)"
        " VALUES ('CC09', 'Test work', 'marketplace', 'display')"
    )
    db.execute("INSERT INTO services (id, title, description, type) VALUES ('s1', 'S', 'D', 'Appraisal')")
    db.execute("INSERT INTO masterclasses (id, title, description) VALUES ('m1', 'M', 'D')")
    db.execute(
        "INSERT INTO artwork_enquiries (user_id, artwork_id, subject, message)"
        " VALUES ('7', 'CC09', 'Hi', 'Interested')"
    )
    db.execute(
        "INSERT INTO service_enquiries (user_id, service_id, subject, message)"
        " VALUES ('7', 's1', 'Hi', 'Interested')"
    )
    db.execute(
        "INSERT INTO masterclass_enquiries (user_id, masterclass_id, subject, message,"
        " selected_type) VALUES ('7', 'm1', 'Hi', 'Interested', 'Group')"
    )
    db.commit()


def test_delete_profile_removes_the_user_and_their_enquiries(api, token, db):
    _add_enquiries_for_user_7(db)
    try:
        response = api.delete("/users/profile", headers=auth_header(token))
        assert response.status_code == 200
        assert response.json() == {"message": "User account deleted successfully"}
        for table in ("users", "artwork_enquiries", "service_enquiries", "masterclass_enquiries"):
            assert db.execute(f"SELECT count(*) AS n FROM {table}").fetchone() == {"n": 0}
        # The artwork, service and masterclass themselves stay.
        assert db.execute("SELECT id FROM artworks").fetchall() == [{"id": "CC09"}]
    finally:
        db.execute("TRUNCATE artwork_enquiries, service_enquiries, masterclass_enquiries")
        db.execute("DELETE FROM artworks WHERE id = 'CC09'")
        db.execute("DELETE FROM services WHERE id = 's1'")
        db.execute("DELETE FROM masterclasses WHERE id = 'm1'")
        db.commit()


def test_delete_profile_of_deleted_user_answers_500_like_express(api, token, db):
    db.execute("DELETE FROM users WHERE id = '7'")
    db.commit()
    response = api.delete("/users/profile", headers=auth_header(token))
    assert response.status_code == 500
    assert response.json() == {"error": "Failed to delete user account"}
