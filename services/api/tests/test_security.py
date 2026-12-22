"""Checks that passwords and login tokens work exactly as they do in Express.

The hash and tokens below were made with the same Node packages and settings
the Express app uses (bcrypt 5.1.1 with 12 rounds, jsonwebtoken 9.0.2 with
jwt.sign({ payload }, secret)). They hold made-up test values only.
"""

from datetime import datetime, timezone

import jwt
import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from app.errors import add_error_handlers
from app.security import (
    InvalidToken,
    create_token,
    current_user,
    hash_password,
    read_token,
    verify_password,
)

TEST_SECRET = "test-secret-not-real-0123456789abcdef"
PASSWORD = "correct horse battery staple"
# bcrypt.hashSync(PASSWORD, 12) from Node's bcrypt 5.1.1.
EXPRESS_HASH = "$2b$12$6MbERs1jTRIVQqdkaAUuKObY8xfDi.B5ENfzrYxIqWOTj2NSzNCle"
EXPRESS_PAYLOAD = {
    "userId": "3f1c6a2e-0000-4000-8000-000000000001",
    "email": "test.user@example.com",
    "firstName": "Test",
    "lastName": "User",
    "phoneNumber": "+65 0000 0000",
}
# Node's jsonwebtoken 9.0.2: jwt.sign({ payload: EXPRESS_PAYLOAD }, TEST_SECRET),
# with an expiry in the year 2100 so this test never goes stale.
EXPRESS_TOKEN = (
    "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJwYXlsb2FkIjp7InVzZXJJZCI6IjNmMWM2YTJlLTAwMDAt"
    "NDAwMC04MDAwLTAwMDAwMDAwMDAwMSIsImVtYWlsIjoidGVzdC51c2VyQGV4YW1wbGUuY29tIiwiZmlyc3RO"
    "YW1lIjoiVGVzdCIsImxhc3ROYW1lIjoiVXNlciIsInBob25lTnVtYmVyIjoiKzY1IDAwMDAgMDAwMCJ9LCJp"
    "YXQiOjE3NjY0NDgwMDAsImV4cCI6NDEwMjQ0NDgwMH0.-krNZHRa-lmUHcwRhYxH8tDmzT19G0FAdjplzqf5MUY"
)
# The same, but it expired in November 2023.
EXPIRED_EXPRESS_TOKEN = (
    "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJwYXlsb2FkIjp7InVzZXJJZCI6IjNmMWM2YTJlLTAwMDAt"
    "NDAwMC04MDAwLTAwMDAwMDAwMDAwMSIsImVtYWlsIjoidGVzdC51c2VyQGV4YW1wbGUuY29tIiwiZmlyc3RO"
    "YW1lIjoiVGVzdCIsImxhc3ROYW1lIjoiVXNlciIsInBob25lTnVtYmVyIjoiKzY1IDAwMDAgMDAwMCJ9LCJp"
    "YXQiOjE3MDAwMDAwMDAsImV4cCI6MTcwMDYwNDgwMH0.66919Qk2P2scDK_8O9HuNx0aZsq0E3eNarNQcs5vzUw"
)
USER_ROW = {
    "id": EXPRESS_PAYLOAD["userId"],
    "email": "test.user@example.com",
    "first_name": "Test",
    "last_name": "User",
    "phone_number": "+65 0000 0000",
}


@pytest.fixture(autouse=True)
def jwt_secret(monkeypatch):
    # Every test here gets a fake secret; nothing real is ever used.
    monkeypatch.setenv("JWT_SECRET", TEST_SECRET)


# --- passwords ---------------------------------------------------------------


def test_existing_express_password_still_valid():
    assert verify_password(PASSWORD, EXPRESS_HASH)


def test_wrong_password_rejected():
    assert not verify_password("wrong password", EXPRESS_HASH)


def test_new_hash_uses_12_rounds_and_verifies():
    hashed = hash_password(PASSWORD)
    assert hashed.startswith("$2b$12$")
    assert hashed != PASSWORD
    assert verify_password(PASSWORD, hashed)


def test_same_password_gets_a_different_hash_each_time():
    assert hash_password(PASSWORD) != hash_password(PASSWORD)


def test_broken_stored_hash_counts_as_wrong_password():
    assert not verify_password(PASSWORD, "not-a-bcrypt-hash")


def test_passwords_longer_than_72_bytes_work_like_node():
    # Node's bcrypt only uses the first 72 bytes; Python's would refuse them.
    long_password = "x" * 80
    hashed = hash_password(long_password)
    assert verify_password(long_password, hashed)
    assert verify_password("x" * 72 + "different end", hashed)


# --- tokens ------------------------------------------------------------------


def test_token_made_by_express_is_accepted():
    assert read_token(EXPRESS_TOKEN) == EXPRESS_PAYLOAD


def test_new_token_has_the_express_shape():
    token = create_token(USER_ROW)
    claims = jwt.decode(token, TEST_SECRET, algorithms=["HS256"])
    assert claims["payload"] == EXPRESS_PAYLOAD
    assert jwt.get_unverified_header(token)["alg"] == "HS256"


def test_new_token_lasts_7_days():
    claims = jwt.decode(create_token(USER_ROW), TEST_SECRET, algorithms=["HS256"])
    assert claims["exp"] - claims["iat"] == 7 * 24 * 60 * 60
    now = datetime.now(timezone.utc).timestamp()
    assert abs(claims["iat"] - now) < 60


def test_new_token_reads_back():
    assert read_token(create_token(USER_ROW)) == EXPRESS_PAYLOAD


def test_expired_token_rejected():
    with pytest.raises(InvalidToken):
        read_token(EXPIRED_EXPRESS_TOKEN)


def test_token_signed_with_another_secret_rejected(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", "a-different-secret-also-not-real-0123")
    with pytest.raises(InvalidToken):
        read_token(EXPRESS_TOKEN)


def test_unsigned_token_rejected():
    # An "alg: none" token has no signature; it must never be trusted.
    forged = jwt.encode({"payload": EXPRESS_PAYLOAD}, key=None, algorithm="none")
    with pytest.raises(InvalidToken):
        read_token(forged)


def test_token_without_payload_rejected():
    token = jwt.encode({"userId": "x"}, TEST_SECRET, algorithm="HS256")
    with pytest.raises(InvalidToken):
        read_token(token)


def test_missing_secret_is_a_clear_error(monkeypatch):
    monkeypatch.delenv("JWT_SECRET")
    with pytest.raises(RuntimeError, match="JWT_SECRET"):
        create_token(USER_ROW)


# --- the signed-in-user check for protected addresses ---------------------------


@pytest.fixture
def protected_client():
    # A tiny app with one protected address, just for these tests.
    app = FastAPI()
    add_error_handlers(app)

    @app.get("/whoami")
    def whoami(user: dict = Depends(current_user)):
        return user

    with TestClient(app) as client:
        yield client


def test_protected_address_accepts_express_token(protected_client):
    response = protected_client.get(
        "/whoami", headers={"Authorization": f"Bearer {EXPRESS_TOKEN}"}
    )
    assert response.status_code == 200
    assert response.json() == EXPRESS_PAYLOAD


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"Authorization": ""},
        {"Authorization": "Bearer"},
        {"Authorization": "Bearer not-a-token"},
        {"Authorization": f"Bearer {EXPIRED_EXPRESS_TOKEN}"},
    ],
    ids=["no-header", "empty", "no-token", "garbage", "expired"],
)
def test_protected_address_refuses_bad_tokens_like_express(protected_client, headers):
    response = protected_client.get("/whoami", headers=headers)
    assert response.status_code == 401
    assert response.json() == {"error": "Invalid token."}
