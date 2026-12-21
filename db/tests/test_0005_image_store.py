"""Tests for 0005: every image row records its store (cloudinary or supabase)."""

import psycopg
import pytest


def add_work_and_image(db, store):
    artist_id = db.execute(
        "INSERT INTO artists (name_en) VALUES ('Test Artist') RETURNING id"
    ).fetchone()[0]
    artwork_id = db.execute(
        "INSERT INTO artworks (artist_id, title_en, source, usage_rights)"
        " VALUES (%s, 'Test Work', 'test', 'display') RETURNING id",
        (artist_id,),
    ).fetchone()[0]
    return db.execute(
        "INSERT INTO artwork_images (artwork_id, kind, storage_path, store, source, usage_rights)"
        " VALUES (%s, 'full', 'https://example.test/a.jpg', %s, 'test', 'display') RETURNING id",
        (artwork_id, store),
    ).fetchone()[0]


@pytest.mark.parametrize("store", ["cloudinary", "supabase"])
def test_known_stores_accepted(db, store):
    add_work_and_image(db, store)


def test_unknown_store_rejected(db):
    with pytest.raises(psycopg.errors.CheckViolation):
        add_work_and_image(db, "dropbox")


def test_store_required(db):
    with pytest.raises(psycopg.errors.NotNullViolation):
        add_work_and_image(db, None)


def test_public_artwork_images_includes_store(db):
    image_id = add_work_and_image(db, "cloudinary")
    row = db.execute(
        "SELECT store FROM public_artwork_images WHERE id = %s", (image_id,)
    ).fetchone()
    assert row == ("cloudinary",)
