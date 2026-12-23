"""GET, PUT and DELETE /users/profile, answering exactly like controllers/users.js.

Every address here needs a valid login token (the current_user check), like
Express's verifyToken middleware. The "*" in each function lets conn come
last, so the token is checked before a database connection is taken, as in
Express (a bad token gets 401 even if the database is down).
"""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from psycopg import sql

from app.body import is_truthy, json_body
from app.db import DbConnection
from app.errors import express_catch
from app.security import current_user

router = APIRouter(prefix="/users")

# The fields PUT may change, as {website name: database column}.
EDITABLE = {"firstName": "first_name", "lastName": "last_name", "phoneNumber": "phone_number"}


def js_date(value: datetime) -> str:
    """A date as JavaScript writes it in JSON: UTC, milliseconds, ending in Z."""
    utc = value.astimezone(timezone.utc)
    return utc.strftime("%Y-%m-%dT%H:%M:%S.") + f"{utc.microsecond // 1000:03d}Z"


def _profile(row: dict) -> dict:
    return {
        "id": row["id"],
        "email": row["email"],
        "firstName": row["first_name"],
        "lastName": row["last_name"],
        "phoneNumber": row["phone_number"],
    }


@router.get("/profile")
def get_profile(*, user: dict = Depends(current_user), conn: DbConnection):
    with express_catch("Failed to fetch user profile"):
        row = conn.execute(
            "SELECT id, email, first_name, last_name, phone_number, created_at"
            " FROM users WHERE id = %s",
            (str(user["userId"]),),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="User not found")
        return {**_profile(row), "createdAt": js_date(row["created_at"])}


@router.put("/profile")
def update_profile(
    *,
    user: dict = Depends(current_user),
    body: dict = Depends(json_body),
    conn: DbConnection,
):
    with express_catch("Failed to update user profile"):
        if is_truthy(body.get("hashedPassword")) or is_truthy(body.get("id")):
            raise HTTPException(status_code=400, detail="Invalid fields in update request")

        # Like Prisma: a field left out stays as it is; null clears it.
        changes = {}
        for field, column in EDITABLE.items():
            if field in body:
                value = body[field]
                if value is not None and not isinstance(value, str):
                    raise ValueError(f"{field} must be text or null")
                changes[column] = value

        user_id = str(user["userId"])
        columns = sql.SQL("id, email, first_name, last_name, phone_number")
        if changes:
            # e.g. UPDATE users SET "first_name" = %s, "phone_number" = %s WHERE id = %s
            sets = sql.SQL(", ").join(
                sql.SQL("{} = %s").format(sql.Identifier(column)) for column in changes
            )
            query = sql.SQL("UPDATE users SET {} WHERE id = %s RETURNING {}").format(sets, columns)
            params = [*changes.values(), user_id]
        else:
            query = sql.SQL("SELECT {} FROM users WHERE id = %s").format(columns)
            params = [user_id]

        row = conn.execute(query, params).fetchone()
        if row is None:
            # Prisma's update throws when the user is gone, so Express answers 500.
            raise LookupError("user not found")
        return _profile(row)


@router.delete("/profile")
def delete_profile(*, user: dict = Depends(current_user), conn: DbConnection):
    with express_catch("Failed to delete user account"):
        user_id = str(user["userId"])
        # All in one transaction: if anything fails, nothing is deleted.
        for table in ("artwork_enquiries", "service_enquiries", "masterclass_enquiries"):
            conn.execute(
                sql.SQL("DELETE FROM {} WHERE user_id = %s").format(sql.Identifier(table)),
                (user_id,),
            )
        if conn.execute("DELETE FROM users WHERE id = %s", (user_id,)).rowcount != 1:
            raise LookupError("user not found")
        return {"message": "User account deleted successfully"}
