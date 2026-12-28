"""GET /masterclasses, answering like controllers/masterclasses.js."""

from fastapi import APIRouter

from app.dates import js_date
from app.db import DbConnection
from app.errors import express_catch

router = APIRouter(prefix="/masterclasses")


@router.get("")
def list_masterclasses(conn: DbConnection):
    """Every masterclass, newest first."""
    with express_catch("Failed to fetch masterclasses"):
        rows = conn.execute(
            "SELECT id, title, description, image_url, created_at"
            " FROM masterclasses ORDER BY created_at DESC, id"
        ).fetchall()
        return [
            {
                "id": row["id"],
                "title": row["title"],
                "description": row["description"],
                "imageUrl": row["image_url"],
                "createdAt": js_date(row["created_at"]),
            }
            for row in rows
        ]
