"""GET /artists, /artists/featured and /artists/{id}, answering like controllers/artists.js.

Lists come oldest first (Express sets no order, so the database chose one).
"""

from fastapi import APIRouter, HTTPException

from app.catalogue import (
    ARTIST_COLUMNS,
    ARTWORK_SELECT,
    artist_json,
    artwork_json,
    with_featured_work,
)
from app.dates import js_date
from app.db import DbConnection
from app.errors import express_catch

router = APIRouter(prefix="/artists")


# Must stay above /{artist_id}, or "featured" would be read as an artist's ID.
@router.get("/featured")
def get_featured_artist(conn: DbConnection):
    with express_catch("Failed to fetch featured artist"):
        row = conn.execute(
            f"SELECT {ARTIST_COLUMNS} FROM artists WHERE is_featured"
            " ORDER BY created_at, id LIMIT 1"
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="No featured artist found")
        return with_featured_work(conn, [row])[0]


@router.get("")
def list_artists(conn: DbConnection):
    with express_catch("Failed to fetch artists"):
        rows = conn.execute(
            f"SELECT {ARTIST_COLUMNS} FROM artists ORDER BY created_at, id"
        ).fetchall()
        return with_featured_work(conn, rows)


@router.get("/{artist_id}")
def get_artist(artist_id: str, conn: DbConnection):
    with express_catch("Failed to fetch artist"):
        row = conn.execute(
            f"SELECT {ARTIST_COLUMNS} FROM artists WHERE id = %s", (artist_id,)
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Artist not found")
        works = conn.execute(
            ARTWORK_SELECT + " WHERE w.artist_id = %s ORDER BY w.created_at, w.id", (artist_id,)
        ).fetchall()
        articles = conn.execute(
            "SELECT id, title, source, url, image_url, content, date, artist_id, created_at"
            " FROM media_articles WHERE artist_id = %s ORDER BY created_at, id",
            (artist_id,),
        ).fetchall()
        return {
            **artist_json(row),
            "artworks": [artwork_json(work) for work in works],
            "mediaArticles": [_article_json(article) for article in articles],
        }


def _article_json(row: dict) -> dict:
    return {
        "id": row["id"],
        "title": row["title"],
        "source": row["source"],
        "url": row["url"],
        "imageUrl": row["image_url"],
        "content": row["content"],
        "date": js_date(row["date"]) if row["date"] else None,
        "artistId": row["artist_id"],
        "createdAt": js_date(row["created_at"]),
    }
