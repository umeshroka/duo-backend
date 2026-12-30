"""Turn the new catalogue tables into the artist and artwork answers Express sends.

The website expects the old field names (title, imageUrl, price, ...). In the
new database those facts live in several tables, so this file puts them back
together. It reads works, images and prices only through the public_ views,
which hide everything marked training_only.
"""

from psycopg import Connection

from app.dates import js_date

ARTIST_COLUMNS = (
    "id, COALESCE(name_en, name_zh) AS name, bio, about, nationality,"
    " birth_year, death_year, is_featured, created_at"
)

# One row per work cleared for display, with its picture and price looked up.
# - image_url: the primary picture first, then a full view, then the oldest.
#   Only 'cloudinary' rows hold a full web address; a Supabase path is not one.
# - price: the asking price of the open listing (the database allows one per
#   work). No open listing, or one with no price, gives NULL: no price shown.
ARTWORK_SELECT = """
    SELECT w.id, COALESCE(w.title_en, w.title_zh) AS title, w.description,
           w.long_description, w.medium, w.category, w.mounting, w.height_cm,
           w.width_cm, w.pieces, w.year, w.is_featured, w.created_at, w.artist_id, w.tags,
           (SELECT i.storage_path FROM public_artwork_images i
             WHERE i.artwork_id = w.id AND i.store = 'cloudinary'
             ORDER BY i.is_primary DESC, (i.kind = 'full') DESC, i.created_at, i.id
             LIMIT 1) AS image_url,
           (SELECT l.asking_price FROM public_listings l
             WHERE l.artwork_id = w.id AND l.status IN ('active', 'reserved')) AS price
      FROM public_artworks w
"""


def _number(value) -> float | None:
    """Postgres exact decimals arrive as Decimal; JSON needs a plain number."""
    return None if value is None else float(value)


def artist_json(row: dict) -> dict:
    """An artist's own fields, named as in Express."""
    return {
        "id": row["id"],
        "name": row["name"],
        "bio": row["bio"],
        "about": row["about"],
        "nationality": row["nationality"],
        "birthYear": row["birth_year"],
        "deathYear": row["death_year"],
        "isFeatured": row["is_featured"],
        "createdAt": js_date(row["created_at"]),
    }


def artwork_json(row: dict) -> dict:
    """An artwork's own fields, named as in Express, plus "pieces".

    Sizes are real cm now, and are the size of one piece: a couplet is two
    scrolls, so it has "pieces": 2.
    """
    return {
        "id": row["id"],
        "title": row["title"],
        "description": row["description"],
        "longDescription": row["long_description"],
        "imageUrl": row["image_url"],
        "medium": row["medium"],
        "category": row["category"],
        "mounting": row["mounting"],
        "heightCm": _number(row["height_cm"]),
        "widthCm": _number(row["width_cm"]),
        "pieces": row["pieces"],
        "year": row["year"],
        "price": _number(row["price"]),
        "isFeatured": row["is_featured"],
        "createdAt": js_date(row["created_at"]),
        "artistId": row["artist_id"],
        "additionalTags": row["tags"],
    }


def with_featured_work(conn: Connection, artists: list[dict]) -> list[dict]:
    """Artist answers, each with "artworks" holding at most one featured work."""
    rows = conn.execute(
        ARTWORK_SELECT + " WHERE w.is_featured AND w.artist_id = ANY(%s)"
        " ORDER BY w.created_at, w.id",
        ([artist["id"] for artist in artists],),
    ).fetchall()
    first_work = {}
    for row in rows:
        # setdefault keeps the first work seen for each artist, ignoring later ones.
        first_work.setdefault(row["artist_id"], artwork_json(row))
    return [
        {
            **artist_json(artist),
            "artworks": [first_work[artist["id"]]] if artist["id"] in first_work else [],
        }
        for artist in artists
    ]
