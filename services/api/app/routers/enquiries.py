"""POST /artwork-enquiries, /service-enquiries and /masterclass-enquiries.

They answer exactly like controllers/artworkEnquiry.js, serviceEnquiry.js and
masterclassEnquiry.js, with the checks in the same order. Every address needs a
valid login token, and the enquiry is saved under that signed-in user.

Works with no price or no listing can be enquired about too: the price is
never looked at here. Every saved enquiry is also emailed to Umesh
(app/notify.py), after the visitor has their answer.
"""

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from psycopg import Connection, sql

from app.body import is_truthy, json_body
from app.db import DbConnection
from app.errors import express_catch
from app.notify import build_email, send_email
from app.security import current_user

router = APIRouter()

MASTERCLASS_TYPES = ["Individual", "Group", "Corporate"]


def _check_filled_in(body: dict, fields: list[str], message: str) -> None:
    """Answer 400 if any field is missing or empty, like Express's if (!subject || ...)."""
    if not all(is_truthy(body.get(field)) for field in fields):
        raise HTTPException(status_code=400, detail=message)


def _find(conn: Connection, table: str, row_id, name: str) -> dict:
    """The row with this ID, or a 404 answer if the table has none."""
    if not isinstance(row_id, str):
        raise ValueError("the ID must be text")  # Prisma refuses it too: a 500
    query = sql.SQL("SELECT * FROM {} WHERE id = %s").format(sql.Identifier(table))
    row = conn.execute(query, (row_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail=f"{name} not found")
    return row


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


def _email_umesh(
    tasks: BackgroundTasks,
    conn: Connection,
    user: dict,
    kind: str,
    enquiry_id: str,
    item: str,
    body: dict,
) -> None:
    """Line up the email about a saved enquiry; it is sent after the answer goes out."""
    # The visitor's details come from the database, since a login token can be
    # up to 7 days old and hold an email they have since changed.
    visitor = conn.execute(
        "SELECT email, first_name, last_name, phone_number FROM users WHERE id = %s",
        (str(user["userId"]),),
    ).fetchone()
    tasks.add_task(send_email, build_email(kind, enquiry_id, item, visitor, body), enquiry_id)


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
    *,
    user: dict = Depends(current_user),
    body: dict = Depends(json_body),
    conn: DbConnection,
    tasks: BackgroundTasks,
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
        work = _find(conn, "public_artworks", artwork_id, "Artwork")
        enquiry_id = _save(conn, "artwork_enquiries", user, body, {"artwork_id": artwork_id})
        title = work["title_en"] or work["title_zh"] or "Untitled"
        item = f"{title} (artwork {artwork_id})"
        _email_umesh(tasks, conn, user, "artwork", enquiry_id, item, body)
        return _submitted("artwork", enquiry_id)


@router.post("/service-enquiries", status_code=201)
def create_service_enquiry(
    *,
    user: dict = Depends(current_user),
    body: dict = Depends(json_body),
    conn: DbConnection,
    tasks: BackgroundTasks,
):
    with express_catch("Failed to create service enquiry"):
        _check_filled_in(
            body,
            ["subject", "message", "serviceId"],
            "Subject, message, and service ID are required",
        )
        service_id = body["serviceId"]
        service = _find(conn, "services", service_id, "Service")
        enquiry_id = _save(conn, "service_enquiries", user, body, {"service_id": service_id})
        _email_umesh(tasks, conn, user, "service", enquiry_id, service["title"], body)
        return _submitted("service", enquiry_id)


@router.post("/masterclass-enquiries", status_code=201)
def create_masterclass_enquiry(
    *,
    user: dict = Depends(current_user),
    body: dict = Depends(json_body),
    conn: DbConnection,
    tasks: BackgroundTasks,
):
    with express_catch("Failed to create masterclass enquiry"):
        _check_filled_in(
            body,
            ["subject", "message", "masterclassId", "selectedType"],
            "Subject, message, masterclass ID, and selected type are required",
        )
        masterclass_id, selected_type = body["masterclassId"], body["selectedType"]
        masterclass = _find(conn, "masterclasses", masterclass_id, "Masterclass")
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
        _email_umesh(tasks, conn, user, "masterclass", enquiry_id, masterclass["title"], body)
        return _submitted("masterclass", enquiry_id)
