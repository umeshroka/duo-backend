"""GET /editorials and /editorials/{id}, answering like controllers/editorials.js."""

from fastapi import APIRouter, HTTPException

from app.dates import js_date
from app.db import DbConnection
from app.errors import express_catch

router = APIRouter(prefix="/editorials")

COLUMNS = "id, title, content, image_url, author, published_at, created_at, tags"


@router.get("")
def list_editorials(conn: DbConnection):
    """Every editorial, most recently published first."""
    with express_catch("Failed to fetch editorials"):
        rows = conn.execute(
            f"SELECT {COLUMNS} FROM editorials ORDER BY published_at DESC, id"
        ).fetchall()
        return [_editorial_json(row) for row in rows]


@router.get("/{editorial_id}")
def get_editorial(editorial_id: str, conn: DbConnection):
    with express_catch("Failed to fetch editorial"):
        row = conn.execute(
            f"SELECT {COLUMNS} FROM editorials WHERE id = %s", (editorial_id,)
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Editorial not found")
        return _editorial_json(row)


def _editorial_json(row: dict) -> dict:
    return {
        "id": row["id"],
        "title": row["title"],
        "content": row["content"],
        "imageUrl": row["image_url"],
        "author": row["author"],
        "publishedAt": js_date(row["published_at"]),
        "createdAt": js_date(row["created_at"]),
        "tags": row["tags"],
    }
