"""Passwords and login tokens, made to work exactly like the Express app.

Express (controllers/auth.js, middleware/verify-token.js) uses:
- bcrypt with 12 rounds for passwords, so every saved hash must still match;
- a JSON Web Token (a signed text the browser keeps after signing in) holding
  {"payload": {userId, email, firstName, lastName, phoneNumber}}, signed with
  the JWT_SECRET setting (HS256, the jsonwebtoken default) and valid 7 days.

The current website reads the token's "payload" part itself, so the shape must
not change until the front end does. Nothing here touches the database.
"""

import os
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Header, HTTPException

BCRYPT_ROUNDS = 12
TOKEN_LIFETIME = timedelta(days=7)
TOKEN_ALGORITHM = "HS256"
# bcrypt only ever looks at the first 72 bytes of a password. Node's bcrypt
# drops the rest quietly; Python's refuses longer ones, so cut them the same way.
BCRYPT_MAX_BYTES = 72


class InvalidToken(Exception):
    """The token is missing, broken, signed with another secret or expired."""


def _password_bytes(password: str) -> bytes:
    return password.encode("utf-8")[:BCRYPT_MAX_BYTES]


def hash_password(password: str) -> str:
    """Turn a new password into a bcrypt hash to store (never store the password)."""
    salt = bcrypt.gensalt(rounds=BCRYPT_ROUNDS)
    return bcrypt.hashpw(_password_bytes(password), salt).decode("ascii")


def verify_password(password: str, hashed: str) -> bool:
    """True if the password matches a stored hash, including hashes Express made."""
    try:
        return bcrypt.checkpw(_password_bytes(password), hashed.encode("ascii"))
    except (ValueError, UnicodeEncodeError):
        # Not a bcrypt hash at all: treat it as a wrong password, not a crash.
        return False


def _jwt_secret() -> str:
    secret = os.environ.get("JWT_SECRET")
    if not secret:
        raise RuntimeError("JWT_SECRET is not set (put it in services/api/.env or the host's settings)")
    return secret


def create_token(user: dict) -> str:
    """Make the 7-day login token for a user, in the same shape Express makes."""
    now = datetime.now(timezone.utc)
    claims = {
        "payload": {
            "userId": str(user["id"]),
            "email": user["email"],
            "firstName": user.get("first_name"),
            "lastName": user.get("last_name"),
            "phoneNumber": user.get("phone_number"),
        },
        "iat": int(now.timestamp()),
        "exp": int((now + TOKEN_LIFETIME).timestamp()),
    }
    return jwt.encode(claims, _jwt_secret(), algorithm=TOKEN_ALGORITHM)


def read_token(token: str) -> dict:
    """Check a token and return its payload (userId, email, ...), or raise InvalidToken."""
    secret = _jwt_secret()
    try:
        claims = jwt.decode(token, secret, algorithms=[TOKEN_ALGORITHM])
    except jwt.PyJWTError as error:
        raise InvalidToken(str(error)) from error
    payload = claims.get("payload")
    if not isinstance(payload, dict) or not payload.get("userId"):
        raise InvalidToken("token has no payload with a userId")
    return payload


def current_user(authorization: str | None = Header(default=None)) -> dict:
    """For protected addresses: the signed-in user's token payload, or a 401.

    Like Express, it takes the second word of the Authorization header
    ("Bearer <token>") and answers {"error": "Invalid token."} on any problem.
    """
    parts = (authorization or "").split(" ")
    if len(parts) < 2 or not parts[1]:
        raise HTTPException(status_code=401, detail="Invalid token.")
    try:
        return read_token(parts[1])
    except (InvalidToken, RuntimeError):
        # RuntimeError = JWT_SECRET not set; Express also answers 401 then.
        raise HTTPException(status_code=401, detail="Invalid token.")
