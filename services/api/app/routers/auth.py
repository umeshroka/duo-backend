"""POST /auth/sign-up and POST /auth/sign-in, answering exactly like controllers/auth.js."""

from fastapi import APIRouter, Depends, HTTPException

from app.body import json_body
from app.db import DbConnection
from app.errors import express_catch
from app.security import create_token, hash_password, verify_password

router = APIRouter(prefix="/auth")

USER_COLUMNS = "id, email, first_name, last_name, phone_number"


def _require_text(value, *, optional: bool = False) -> None:
    """Refuse a field Prisma would refuse (Express then answers 500 from its catch)."""
    if value is None and optional:
        return
    if not isinstance(value, str):
        raise ValueError("expected text")


def _token_and_user(row: dict) -> dict:
    """The answer Express sends after signing up or in: a token and the user."""
    return {
        "token": create_token(row),
        "user": {
            "id": row["id"],
            "email": row["email"],
            "firstName": row["first_name"],
            "lastName": row["last_name"],
        },
    }


# The "*" lets conn come last, so FastAPI reads the body before taking a
# database connection, in the same order as Express.
@router.post("/sign-up", status_code=201)
def sign_up(*, body: dict = Depends(json_body), conn: DbConnection):
    with express_catch("Failed to create account"):
        email = body.get("email")
        _require_text(email)
        if conn.execute("SELECT 1 FROM users WHERE email = %s", (email,)).fetchone():
            raise HTTPException(status_code=409, detail="Email already registered")

        password = body.get("password")
        _require_text(password)
        names = [body.get("firstName"), body.get("lastName"), body.get("phoneNumber")]
        for value in names:
            _require_text(value, optional=True)

        row = conn.execute(
            "INSERT INTO users (email, hashed_password, first_name, last_name, phone_number)"
            f" VALUES (%s, %s, %s, %s, %s) RETURNING {USER_COLUMNS}",
            (email, hash_password(password), *names),
        ).fetchone()
        # If making the token fails, the error undoes the new user row too.
        return _token_and_user(row)


@router.post("/sign-in")
def sign_in(*, body: dict = Depends(json_body), conn: DbConnection):
    with express_catch("Authentication failed"):
        email = body.get("email")
        _require_text(email)
        row = conn.execute(
            f"SELECT {USER_COLUMNS}, hashed_password FROM users WHERE email = %s", (email,)
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=401, detail="Invalid credentials")

        password = body.get("password")
        _require_text(password)
        if not verify_password(password, row["hashed_password"]):
            raise HTTPException(status_code=401, detail="Invalid credentials")
        return _token_and_user(row)
