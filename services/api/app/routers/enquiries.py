"""POST /artwork-enquiries, /service-enquiries and /masterclass-enquiries.

They answer exactly like controllers/artworkEnquiry.js, serviceEnquiry.js and
masterclassEnquiry.js, with the checks in the same order. Every address needs a
valid login token, and the enquiry is saved under that signed-in user.

Works with no price or no listing can be enquired about too: the price is
never looked at here. The email to Umesh on every enquiry is P0-6 chunk 7.
"""

from fastapi import APIRouter, Depends, HTTPException
from psycopg import Connection, sql

from app.body import is_truthy, json_body
from app.db import DbConnection
from app.errors import express_catch
from app.security import current_user

router = APIRouter()

MASTERCLASS_TYPES = ["Individual", "Group", "Corporate"]


def _check_filled_in(body: dict, fields: list[str], message: str) -> None:
    """Answer 400 if any field is missing or empty, like Express's if (!subject || ...)."""
    if not all(is_truthy(body.get(field)) for field in fields):
        raise HTTPException(status_code=400, detail=message)


def _check_exists(conn: Connection, table: str, row_id, name: str) -> None:
    """Answer 404 if the table has no row with this ID."""
    if not isinstance(row_id, str):
        raise ValueError("the ID must be text")  # Prisma refuses it too: a 500
    query = sql.SQL("SELECT 1 FROM {} WHERE id = %s").format(sql.Identifier(table))
    if conn.execute(query, (row_id,)).fetchone() is None:
        raise HTTPException(status_code=404, detail=f"{name} not found")


def _save(conn: Connection, table: str, user: dict, body: dict, extra: dict) -> str:
    """Add one enquiry row and return its new ID. extra = the columns only this table has."""
    row = {
        "user_id": str(user["userId"]),
        "subject": body["subject"],
        "message": body["message"],
        **extra,
    }
    if not all(isinstance(value, str) for value in row.values()):
        raise ValueError("every field must be text")  # Prisma refuses it too: a 500
    # e.g. INSERT INTO "service_enquiries" ("user_id", ...) VALUES (%s, ...) RETURNING id
    query = sql.SQL("INSERT INTO {} ({}) VALUES ({}) RETURNING id").format(
        sql.Identifier(table),
        sql.SQL(", ").join(sql.Identifier(column) for column in row),
        sql.SQL(", ").join(sql.Placeholder() for _ in row),
    )
    return conn.execute(query, list(row.values())).fetchone()["id"]


def _submitted(kind: str, enquiry_id: str) -> dict:
    return {
        "success": True,
        "message": f"Your {kind} enquiry has been submitted successfully.",
        "enquiryId": enquiry_id,
    }


# The "*" lets conn come last, so the token and the body are checked before a
# database connection is taken, as in Express.
@router.post("/artwork-enquiries", status_code=201)
def create_artwork_enquiry(
    *, user: dict = Depends(current_user), body: dict = Depends(json_body), conn: DbConnection
):
    with express_catch("Failed to create artwork enquiry"):
        _check_filled_in(
            body,
            ["subject", "message", "artworkId"],
            "Subject, message, and artwork ID are required",
        )
        artwork_id = body["artworkId"]
        # public_artworks hides training_only works, so those answer 404 like
        # they do on GET /artworks/{id}.
        _check_exists(conn, "public_artworks", artwork_id, "Artwork")
        enquiry_id = _save(conn, "artwork_enquiries", user, body, {"artwork_id": artwork_id})
        return _submitted("artwork", enquiry_id)


@router.post("/service-enquiries", status_code=201)
def create_service_enquiry(
    *, user: dict = Depends(current_user), body: dict = Depends(json_body), conn: DbConnection
):
    with express_catch("Failed to create service enquiry"):
        _check_filled_in(
            body,
            ["subject", "message", "serviceId"],
            "Subject, message, and service ID are required",
        )
        service_id = body["serviceId"]
        _check_exists(conn, "services", service_id, "Service")
        enquiry_id = _save(conn, "service_enquiries", user, body, {"service_id": service_id})
        return _submitted("service", enquiry_id)


@router.post("/masterclass-enquiries", status_code=201)
def create_masterclass_enquiry(
    *, user: dict = Depends(current_user), body: dict = Depends(json_body), conn: DbConnection
):
    with express_catch("Failed to create masterclass enquiry"):
        _check_filled_in(
            body,
            ["subject", "message", "masterclassId", "selectedType"],
            "Subject, message, masterclass ID, and selected type are required",
        )
        masterclass_id, selected_type = body["masterclassId"], body["selectedType"]
        _check_exists(conn, "masterclasses", masterclass_id, "Masterclass")
        if selected_type not in MASTERCLASS_TYPES:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid type. Must be one of: {', '.join(MASTERCLASS_TYPES)}",
            )
        enquiry_id = _save(
            conn,
            "masterclass_enquiries",
            user,
            body,
            {"masterclass_id": masterclass_id, "selected_type": selected_type},
        )
        return _submitted("masterclass", enquiry_id)
