"""GET /artworks and /artworks/{id}, answering like controllers/artworks.js.

A work with no price is still shown (it is not for sale, but people can enquire).
A training_only work answers 404, as if it did not exist.
"""

from fastapi import APIRouter, HTTPException

from app.catalogue import ARTIST_COLUMNS, ARTWORK_SELECT, artist_json, artwork_json
from app.db import DbConnection
from app.errors import express_catch

router = APIRouter(prefix="/artworks")


@router.get("")
def list_artworks(conn: DbConnection):
    with express_catch("Failed to fetch artworks"):
        works = conn.execute(ARTWORK_SELECT + " ORDER BY w.created_at, w.id").fetchall()
        artists = conn.execute(
            "SELECT id, COALESCE(name_en, name_zh) AS name FROM artists"
            " WHERE id = ANY(%s)",
            ([work["artist_id"] for work in works],),
        ).fetchall()
        by_id = {artist["id"]: artist for artist in artists}
        # .get gives None (null) for a work whose artist is unknown.
        return [{**artwork_json(work), "artist": by_id.get(work["artist_id"])} for work in works]


@router.get("/{artwork_id}")
def get_artwork(artwork_id: str, conn: DbConnection):
    with express_catch("Failed to fetch artwork"):
        work = conn.execute(ARTWORK_SELECT + " WHERE w.id = %s", (artwork_id,)).fetchone()
        if work is None:
            raise HTTPException(status_code=404, detail="Artwork not found")
        artist = conn.execute(
            f"SELECT {ARTIST_COLUMNS} FROM artists WHERE id = %s", (work["artist_id"],)
        ).fetchone()
        return {**artwork_json(work), "artist": artist_json(artist) if artist else None}
