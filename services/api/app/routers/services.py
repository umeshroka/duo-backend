"""GET /services, answering like controllers/services.js.

The list comes oldest first (Express sets no order, so the database chose one).
"""

from fastapi import APIRouter

from app.dates import js_date
from app.db import DbConnection
from app.errors import express_catch

router = APIRouter(prefix="/services")


@router.get("")
def list_services(conn: DbConnection):
    with express_catch("Failed to fetch services"):
        rows = conn.execute(
            "SELECT id, title, description, image_url, type, created_at"
            " FROM services ORDER BY created_at, id"
        ).fetchall()
        return [
            {
                "id": row["id"],
                "title": row["title"],
                "description": row["description"],
                "imageUrl": row["image_url"],
                "type": row["type"],
                "createdAt": js_date(row["created_at"]),
            }
            for row in rows
        ]
