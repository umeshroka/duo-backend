"""Tests for 0006: every id and *_id column is text, so old IDs like "CC09" fit."""

import re
import shutil

import psycopg
import pytest
from psycopg import errors

from conftest import throwaway_database
from migrate import apply_migrations, migration_files

# Every foreign key, exactly as 0001-0004 made it (0006 drops and re-adds them).
EXPECTED_FOREIGN_KEYS = {
    ("appraisals", "FOREIGN KEY (artwork_id) REFERENCES artworks(id) ON DELETE RESTRICT"),
    ("artwork_enquiries", "FOREIGN KEY (artwork_id) REFERENCES artworks(id) ON DELETE RESTRICT"),
    ("artwork_enquiries", "FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE RESTRICT"),
    ("artwork_images", "FOREIGN KEY (artwork_id) REFERENCES artworks(id) ON DELETE CASCADE"),
    ("artworks", "FOREIGN KEY (artist_id) REFERENCES artists(id) ON DELETE RESTRICT"),
    ("embeddings", "FOREIGN KEY (image_id) REFERENCES artwork_images(id) ON DELETE CASCADE"),
    ("listings", "FOREIGN KEY (artwork_id) REFERENCES artworks(id) ON DELETE RESTRICT"),
    ("listings", "FOREIGN KEY (seller_id) REFERENCES sellers(id) ON DELETE RESTRICT"),
    ("masterclass_enquiries",
     "FOREIGN KEY (masterclass_id) REFERENCES masterclasses(id) ON DELETE RESTRICT"),
    ("masterclass_enquiries", "FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE RESTRICT"),
    ("media_articles", "FOREIGN KEY (artist_id) REFERENCES artists(id) ON DELETE RESTRICT"),
    ("service_enquiries", "FOREIGN KEY (service_id) REFERENCES services(id) ON DELETE RESTRICT"),
    ("service_enquiries", "FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE RESTRICT"),
    ("sales", "FOREIGN KEY (artwork_id) REFERENCES artworks(id) ON DELETE RESTRICT"),
}
UUID_TEXT = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$")


def add_old_style_work(db, usage_rights="display"):
    """An artist "1" and a work "CC09", IDs shaped like the live database's."""
    db.execute("INSERT INTO artists (id, name_en) VALUES ('1', 'Old Artist')")
    db.execute("INSERT INTO artworks (id, artist_id, title_en, source, usage_rights)"
               " VALUES ('CC09', '1', 'Old Work', 'marketplace', %s)", (usage_rights,))
    db.execute("INSERT INTO artwork_images (id, artwork_id, kind, storage_path, store, source,"
               " usage_rights) VALUES ('img-1', 'CC09', 'full', 'https://x.test/cc09.jpg',"
               " 'cloudinary', 'marketplace', %s)", (usage_rights,))


def must_fail(db, error, statement, params=()):
    with pytest.raises(error), db.transaction():
        db.execute(statement, params)


def test_no_uuid_columns_left(db):
    rows = db.execute(
        "SELECT table_name, column_name FROM information_schema.columns"
        " WHERE table_schema = 'public' AND data_type = 'uuid'").fetchall()
    assert rows == []


def test_every_id_column_is_text(db):
    rows = db.execute(
        "SELECT c.table_name, c.column_name, c.data_type FROM information_schema.columns c"
        " JOIN information_schema.tables t USING (table_schema, table_name)"
        " WHERE c.table_schema = 'public' AND t.table_type = 'BASE TABLE'"
        " AND c.table_name <> 'schema_migrations'"
        " AND (c.column_name = 'id' OR c.column_name LIKE '%\\_id')").fetchall()
    assert len(rows) == 30  # 16 tables' ids + 14 link columns
    assert {data_type for _, _, data_type in rows} == {"text"}


def test_old_style_ids_accepted_and_linked(db):
    add_old_style_work(db)
    row = db.execute("SELECT a.id, a.artist_id, i.id FROM artworks a"
                     " JOIN artwork_images i ON i.artwork_id = a.id").fetchone()
    assert row == ("CC09", "1", "img-1")


def test_new_rows_still_get_an_automatic_id(db):
    artist_id = db.execute(
        "INSERT INTO artists (name_en) VALUES ('New Artist') RETURNING id").fetchone()[0]
    seller_id = db.execute(
        "INSERT INTO sellers (name) VALUES ('New Seller') RETURNING id").fetchone()[0]
    assert UUID_TEXT.match(artist_id)
    assert UUID_TEXT.match(seller_id)


def test_foreign_keys_back_with_the_same_rules(db):
    rows = db.execute(
        "SELECT conrelid::regclass::text, pg_get_constraintdef(oid) FROM pg_constraint"
        " WHERE contype = 'f' AND connamespace = 'public'::regnamespace").fetchall()
    assert set(rows) == EXPECTED_FOREIGN_KEYS
    assert len(rows) == len(EXPECTED_FOREIGN_KEYS)


def test_links_still_checked(db):
    add_old_style_work(db)
    # A work pointing at an artist that does not exist is refused.
    must_fail(db, errors.ForeignKeyViolation,
              "INSERT INTO artworks (artist_id, title_en, source, usage_rights)"
              " VALUES ('no-such-artist', 'X', 'test', 'display')")
    # An artist with works cannot be deleted (RESTRICT).
    must_fail(db, errors.ForeignKeyViolation, "DELETE FROM artists WHERE id = '1'")
    # Deleting a work still deletes its images (CASCADE).
    db.execute("DELETE FROM artworks WHERE id = 'CC09'")
    assert db.execute("SELECT count(*) FROM artwork_images").fetchone() == (0,)


def test_public_views_still_hide_training_only(db):
    add_old_style_work(db, usage_rights="training_only")
    assert db.execute("SELECT count(*) FROM public_artworks WHERE id = 'CC09'").fetchone() == (0,)
    assert db.execute(
        "SELECT count(*) FROM public_artwork_images WHERE artwork_id = 'CC09'").fetchone() == (0,)


def test_public_views_show_display_works_with_old_ids(db):
    add_old_style_work(db)
    assert db.execute("SELECT id FROM public_artworks").fetchall() == [("CC09",)]
    assert db.execute("SELECT id, store FROM public_artwork_images").fetchall() == [
        ("img-1", "cloudinary")]


def test_existing_uuid_rows_keep_their_ids(tmp_path):
    # A database migrated to 0005 that already holds rows: 0006 keeps every ID
    # (written as text) and every link between rows.
    for path in migration_files():
        if path.name < "0006":
            shutil.copy(path, tmp_path / path.name)
    with throwaway_database() as url:
        apply_migrations(url, tmp_path)
        with psycopg.connect(url) as conn:
            artist = conn.execute(
                "INSERT INTO artists (name_en) VALUES ('A') RETURNING id::text").fetchone()[0]
            work = conn.execute(
                "INSERT INTO artworks (artist_id, title_en, source, usage_rights)"
                " VALUES (%s, 'W', 'test', 'display') RETURNING id::text",
                (artist,)).fetchone()[0]
        # 0006 runs, then every migration added since.
        assert apply_migrations(url) == [
            p.name for p in migration_files() if p.name >= "0006"]
        with psycopg.connect(url) as conn:
            row = conn.execute("SELECT id, artist_id FROM public_artworks").fetchone()
    assert row == (work, artist)
