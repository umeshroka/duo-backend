"""The artist and artwork addresses answer like Express, from the new tables.

The expected fields are those of today's Prisma models (prisma/schema.prisma),
which Express sends as they are. All artists, works and prices are made up.
"""

import psycopg
import pytest
from fastapi.testclient import TestClient

from app import db as app_db
from app.main import app

ARTIST_1 = {
    "id": "1", "name": "Artist One", "bio": "A bio", "about": "About them",
    "nationality": "Singaporean", "birthYear": 1950, "deathYear": None,
    "isFeatured": True, "createdAt": "2025-01-01T00:00:00.000Z",
}
WORK_CC09 = {
    "id": "CC09", "title": "Work Nine", "description": "Short", "longDescription": "Long",
    "imageUrl": "https://img.example/CC09.jpg", "medium": "Paper", "category": "Calligraphy",
    "mounting": "Scroll", "heightCm": 137.5, "widthCm": 34, "pieces": 2, "year": 1999, "price": 1200.5,
    "isFeatured": True, "createdAt": "2025-02-01T01:02:03.456Z", "artistId": "1",
    "additionalTags": ["poem", "gift"],
}


def add_work(db, work_id, *, artist="1", featured=False, rights="display", day=2):
    db.execute(
        "INSERT INTO artworks (id, artist_id, title_en, is_featured, source, usage_rights,"
        " created_at) VALUES (%s, %s, %s, %s, 'marketplace', %s, make_date(2025, 2, %s))",
        (work_id, artist, f"Work {work_id}", featured, rights, day),
    )


def add_image(db, work_id, path, *, primary=True, kind="full", store="cloudinary", rights="display"):
    db.execute(
        "INSERT INTO artwork_images (artwork_id, kind, storage_path, store, is_primary, source,"
        " usage_rights) VALUES (%s, %s, %s, %s, %s, 'marketplace', %s)",
        (work_id, kind, path, store, primary, rights),
    )


def add_listing(db, work_id, price, status="active"):
    db.execute(
        "INSERT INTO listings (artwork_id, seller_id, asking_price, currency, status)"
        " VALUES (%s, 's1', %s, 'SGD', %s)",
        (work_id, price, status),
    )


@pytest.fixture
def api(database, db):
    """The app on a small made-up catalogue: two artists and work CC09."""
    db.execute("SET TIME ZONE 'UTC'")
    db.execute(
        "INSERT INTO artists (id, name_en, name_zh, bio, about, nationality, birth_year,"
        " is_featured, created_at) VALUES"
        " ('1', 'Artist One', '甲', 'A bio', 'About them', 'Singaporean', 1950, true, '2025-01-01'),"
        " ('2', NULL, '乙', NULL, NULL, NULL, NULL, false, '2025-01-02')"
    )
    db.execute(
        "INSERT INTO artworks (id, artist_id, title_en, title_zh, description, long_description,"
        " medium, category, mounting, height_cm, width_cm, pieces, year, tags, is_featured, source,"
        " usage_rights, created_at) VALUES ('CC09', '1', 'Work Nine', '九', 'Short', 'Long',"
        " 'Paper', 'Calligraphy', 'Scroll', 137.5, 34, 2, 1999, '{poem,gift}', true, 'marketplace',"
        " 'display', '2025-02-01 01:02:03.456')"
    )
    add_image(db, "CC09", "https://img.example/CC09.jpg")
    db.execute("INSERT INTO sellers (id, name) VALUES ('s1', 'A made-up seller')")
    add_listing(db, "CC09", "1200.50")
    db.commit()
    with TestClient(app) as test_client:
        yield test_client
    db.rollback()
    db.execute("TRUNCATE artists, artworks, artwork_images, sellers, listings, media_articles CASCADE")
    db.commit()


# --- /artworks -------------------------------------------------------------------


def test_artwork_by_id_has_every_express_field_and_its_full_artist(api):
    response = api.get("/artworks/CC09")
    assert response.status_code == 200
    assert response.json() == {**WORK_CC09, "artist": ARTIST_1}


def test_artwork_list_has_only_the_artists_id_and_name(api):
    response = api.get("/artworks")
    assert response.status_code == 200
    assert response.json() == [{**WORK_CC09, "artist": {"id": "1", "name": "Artist One"}}]


def test_work_with_no_pieces_given_is_one_piece(api, db):
    add_work(db, "CC10")
    db.commit()
    assert api.get("/artworks/CC10").json()["pieces"] == 1


def test_unknown_artwork_is_404(api):
    response = api.get("/artworks/nope")
    assert (response.status_code, response.json()) == (404, {"error": "Artwork not found"})


def test_work_with_no_listing_is_shown_with_no_price(api, db):
    add_work(db, "CC10")
    db.commit()
    assert [work["id"] for work in api.get("/artworks").json()] == ["CC09", "CC10"]
    work = api.get("/artworks/CC10").json()
    assert work["price"] is None
    assert (work["imageUrl"], work["heightCm"], work["additionalTags"]) == (None, None, [])


@pytest.mark.parametrize(
    "status, price",
    [("active", 500), ("reserved", 500), ("sold", None), ("withdrawn", None)],
)
def test_price_comes_only_from_an_open_listing(api, db, status, price):
    add_work(db, "CC10")
    add_listing(db, "CC10", 500, status)
    db.commit()
    assert api.get("/artworks/CC10").json()["price"] == price


def test_a_relisted_work_shows_its_current_price(api, db):
    add_listing(db, "CC09", 900, "withdrawn")
    db.commit()
    assert api.get("/artworks/CC09").json()["price"] == 1200.5


def test_work_with_unknown_artist_has_a_null_artist(api, db):
    add_work(db, "CC10", artist=None)
    db.commit()
    assert api.get("/artworks/CC10").json()["artist"] is None
    assert api.get("/artworks").json()[1]["artist"] is None


# --- Data rights: training_only is never served -----------------------------------


def test_training_only_works_never_appear_anywhere(api, db):
    add_work(db, "SECRET", featured=True, rights="training_only", day=1)
    add_image(db, "SECRET", "https://img.example/SECRET.jpg")
    db.commit()
    assert api.get("/artworks/SECRET").status_code == 404
    for address in ("/artworks", "/artists", "/artists/featured", "/artists/1"):
        assert "SECRET" not in api.get(address).text


def test_training_only_image_is_skipped_for_a_display_one(api, db):
    add_work(db, "CC10")
    add_image(db, "CC10", "https://img.example/hidden.jpg", rights="training_only")
    db.commit()
    assert api.get("/artworks/CC10").json()["imageUrl"] is None
    add_image(db, "CC10", "https://img.example/shown.jpg", primary=False)
    db.commit()
    assert api.get("/artworks/CC10").json()["imageUrl"] == "https://img.example/shown.jpg"


def test_primary_image_wins_then_a_full_view(api, db):
    add_work(db, "CC10")
    add_image(db, "CC10", "https://img.example/seal.jpg", primary=False, kind="seal")
    add_image(db, "CC10", "https://img.example/full.jpg", primary=False)
    db.commit()
    assert api.get("/artworks/CC10").json()["imageUrl"] == "https://img.example/full.jpg"
    add_image(db, "CC10", "https://img.example/main.jpg", kind="detail")
    db.commit()
    assert api.get("/artworks/CC10").json()["imageUrl"] == "https://img.example/main.jpg"


def test_a_supabase_path_is_not_sent_as_a_web_address(api, db):
    add_work(db, "CC10")
    add_image(db, "CC10", "originals/CC10.tif", store="supabase")
    db.commit()
    assert api.get("/artworks/CC10").json()["imageUrl"] is None


# --- /artists --------------------------------------------------------------------


def test_artist_list_has_one_featured_work_each_or_none(api, db):
    add_work(db, "CC10", featured=True)  # newer, so CC09 stays the one shown
    add_work(db, "CC11", artist="2")  # not featured
    db.commit()
    response = api.get("/artists")
    assert response.status_code == 200
    first, second = response.json()
    assert first == {**ARTIST_1, "artworks": [WORK_CC09]}
    assert (second["id"], second["name"], second["artworks"]) == ("2", "乙", [])


def test_featured_artist_is_one_object(api):
    response = api.get("/artists/featured")
    assert response.status_code == 200
    assert response.json() == {**ARTIST_1, "artworks": [WORK_CC09]}


def test_no_featured_artist_is_404(api, db):
    db.execute("UPDATE artists SET is_featured = false")
    db.commit()
    response = api.get("/artists/featured")
    assert (response.status_code, response.json()) == (404, {"error": "No featured artist found"})


def test_artist_list_leaves_out_artists_with_no_work_on_display(api, db):
    # Artist 2 has no works at all to begin with.
    assert [artist["id"] for artist in api.get("/artists").json()] == ["1"]
    add_work(db, "SECRET", artist="2", rights="training_only")
    db.commit()
    assert [artist["id"] for artist in api.get("/artists").json()] == ["1"]
    # One display work is enough, and two do not list the artist twice.
    add_work(db, "CC10", artist="2")
    add_work(db, "CC11", artist="2")
    db.commit()
    assert [artist["id"] for artist in api.get("/artists").json()] == ["1", "2"]


def test_artist_list_is_empty_when_no_work_is_on_display(api, db):
    db.execute("UPDATE artworks SET usage_rights = 'training_only'")
    db.commit()
    response = api.get("/artists")
    assert (response.status_code, response.json()) == (200, [])


def test_featured_artist_skips_one_with_no_work_on_display(api, db):
    # Artist 1 is older, so would be chosen if their only work were on display.
    db.execute("UPDATE artists SET is_featured = true")
    db.execute("UPDATE artworks SET usage_rights = 'training_only'")
    add_work(db, "CC10", artist="2")
    db.commit()
    assert api.get("/artists/featured").json()["id"] == "2"


def test_featured_artist_with_no_work_on_display_is_404(api, db):
    db.execute("UPDATE artworks SET usage_rights = 'training_only'")
    db.commit()
    response = api.get("/artists/featured")
    assert (response.status_code, response.json()) == (404, {"error": "No featured artist found"})


def test_artist_by_id_has_all_works_and_press_articles(api, db):
    add_work(db, "CC10")
    db.execute(
        "INSERT INTO media_articles (id, artist_id, title, source, url, image_url, content, date,"
        " created_at) VALUES ('m1', '1', 'T', 'A Paper', 'https://news.example/1', NULL, 'C',"
        " '2024-05-06', '2025-03-01'), ('m2', '1', NULL, NULL, NULL, NULL, NULL, NULL, '2025-03-02')"
    )
    db.commit()
    response = api.get("/artists/1")
    assert response.status_code == 200
    body = response.json()
    assert [work["id"] for work in body["artworks"]] == ["CC09", "CC10"]
    assert body["artworks"][0] == WORK_CC09
    assert body["mediaArticles"][0] == {
        "id": "m1", "title": "T", "source": "A Paper", "url": "https://news.example/1",
        "imageUrl": None, "content": "C", "date": "2024-05-06T00:00:00.000Z", "artistId": "1",
        "createdAt": "2025-03-01T00:00:00.000Z",
    }
    assert body["mediaArticles"][1]["date"] is None
    assert set(body) == {*ARTIST_1, "artworks", "mediaArticles"}


def test_unknown_artist_is_404(api):
    response = api.get("/artists/nope")
    assert (response.status_code, response.json()) == (404, {"error": "Artist not found"})


# --- When the database fails ------------------------------------------------------


@pytest.mark.parametrize(
    "address, message",
    [
        ("/artists", "Failed to fetch artists"),
        ("/artists/featured", "Failed to fetch featured artist"),
        ("/artists/1", "Failed to fetch artist"),
        ("/artworks", "Failed to fetch artworks"),
        ("/artworks/CC09", "Failed to fetch artwork"),
    ],
)
def test_database_error_gives_expresss_500_message(api, address, message):
    class BrokenConnection:
        def execute(self, *args):
            raise psycopg.OperationalError("made-up failure")

    app.dependency_overrides[app_db.get_db] = BrokenConnection
    try:
        response = api.get(address)
    finally:
        app.dependency_overrides.clear()
    assert (response.status_code, response.json()) == (500, {"error": message})
