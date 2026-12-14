"""Tests for db/copy_from_prisma.py against a fake old (Prisma-shaped) database.

Each test gets two brand-new throwaway databases: a fake old one built from
fake_prisma_schema.sql with made-up rows, and a new one with every migration.
"""

from datetime import datetime, timezone
from pathlib import Path

import psycopg
import pytest

from conftest import throwaway_database
from copy_from_prisma import CopyError, copy_all
from migrate import apply_migrations

FAKE_SCHEMA = Path(__file__).with_name("fake_prisma_schema.sql")
A1 = "11111111-1111-4111-8111-111111111111"  # first fake artist
W1 = "22222222-2222-4222-8222-222222222222"  # first fake artwork
U1 = "33333333-3333-4333-8333-333333333333"  # fake user
HASH = "$2b$12$abcdefghijklmnopqrstuuMadeUpHashForTestsOnly0123456789a"
WHEN = datetime(2025, 3, 1, 9, 30)  # Prisma keeps UTC with no zone


def seed(conn):
    """Made-up rows: 3 artists and 31 artworks, as in the real database."""
    q = conn.execute
    for i, artist in enumerate([A1, None, None]):
        q('INSERT INTO "Artist" ("id","name","bio","about","nationality","birthYear","deathYear",'
          '"createdAt") VALUES (COALESCE(%s, gen_random_uuid()::text), %s, %s, %s, %s, 1950, NULL, %s)',
          (artist, f"Artist {i}", "bio", "about", "Singaporean", WHEN))
    q('INSERT INTO "Artwork" ("id","title","imageUrl","medium","category","mounting","heightCm",'
      '"widthCm","price","artistId","additionalTags","createdAt") VALUES '
      "(%s, 'Work 0', 'https://res.cloudinary.com/demo/w0.jpg', 'Paper', 'Calligraphy', 'Scroll',"
      " 130, 60, 1200, %s, NULL, %s)", (W1, A1, WHEN))
    for i in range(1, 31):
        q('INSERT INTO "Artwork" ("id","title","imageUrl","artistId","additionalTags") VALUES '
          "(gen_random_uuid()::text, %s, %s, %s, ARRAY['ink'])",
          (f"Work {i}", f"https://res.cloudinary.com/demo/w{i}.jpg", A1))
    q('INSERT INTO "User" ("id","email","hashedPassword","firstName","createdAt")'
      " VALUES (%s, 'ada@example.test', %s, 'Ada', %s)", (U1, HASH, WHEN))
    q('INSERT INTO "MediaArticle" ("id","title","artistId") VALUES (gen_random_uuid()::text, \'Press\', %s)', (A1,))
    q('INSERT INTO "Editorial" ("id","title","content","imageUrl","author","tags") VALUES '
      "(gen_random_uuid()::text,'No tags','c','https://x.test/e1.jpg','Umesh',NULL),"
      "(gen_random_uuid()::text,'Tagged','c','https://x.test/e2.jpg','Umesh',ARRAY['ink'])")
    mc = q('INSERT INTO "Masterclass" ("id","title","description") VALUES'
           " (gen_random_uuid()::text,'Brush','d') RETURNING id").fetchone()[0]
    sv = q('INSERT INTO "Service" ("id","title","description","type") VALUES'
           " (gen_random_uuid()::text,'Mounting','d','Restoration') RETURNING id").fetchone()[0]
    q('INSERT INTO "ArtworkEnquiry" VALUES (gen_random_uuid()::text,%s,\'s\',\'m\',%s,%s,%s)',
      (U1, W1, WHEN, WHEN))
    q('INSERT INTO "ServiceEnquiry" VALUES (gen_random_uuid()::text,%s,\'s\',\'m\',%s,%s,%s)',
      (U1, sv, WHEN, WHEN))
    q('INSERT INTO "MasterclassEnquiry" VALUES (gen_random_uuid()::text,%s,\'s\',\'m\',%s,\'Group\',%s,%s)',
      (U1, mc, WHEN, WHEN))


@pytest.fixture
def old_url():
    with throwaway_database() as url:
        with psycopg.connect(url) as conn:
            conn.execute(FAKE_SCHEMA.read_text(encoding="utf-8"))
            seed(conn)
        yield url


@pytest.fixture
def new_url():
    with throwaway_database() as url:
        apply_migrations(url)
        yield url


def fetch(url, query, params=()):
    with psycopg.connect(url) as conn:
        conn.execute("SET TIME ZONE 'UTC'")
        return conn.execute(query, params).fetchall()


def test_counts_match_and_are_reported(old_url, new_url):
    report = {table: (old, new) for table, old, new in copy_all(old_url, new_url)}
    assert report["artists"] == (3, 3)
    assert report["artworks"] == (31, 31)
    assert report["artwork_images"] == (31, 31)
    assert report["users"] == (1, 1)
    assert report["sellers"] == (1, 1)
    for table in ("artwork_enquiries", "service_enquiries", "masterclass_enquiries"):
        assert report[table] == (1, 1)


def test_user_password_hash_and_times_kept(old_url, new_url):
    copy_all(old_url, new_url)
    rows = fetch(new_url, "SELECT id::text, hashed_password, first_name, created_at FROM users")
    assert rows == [(U1, HASH, "Ada", WHEN.replace(tzinfo=timezone.utc))]


def test_artwork_fields_and_data_rights(old_url, new_url):
    copy_all(old_url, new_url)
    row = fetch(new_url, "SELECT artist_id::text, title_en, medium, category, mounting, tags,"
                " source, usage_rights, height_cm, width_cm FROM artworks WHERE id = %s", (W1,))
    # Sizes are left for chunk 6; NULL tags become an empty list.
    assert row == [(A1, "Work 0", "Paper", "Calligraphy", "Scroll", [], "marketplace",
                    "display", None, None)]


def test_images_are_cloudinary_with_current_url(old_url, new_url):
    copy_all(old_url, new_url)
    rows = fetch(new_url, "SELECT kind, storage_path, store, is_primary, source, usage_rights"
                 " FROM artwork_images WHERE artwork_id = %s", (W1,))
    assert rows == [("full", "https://res.cloudinary.com/demo/w0.jpg", "cloudinary", True,
                     "marketplace", "display")]


def test_one_seller_row_for_kee_meng_cheng(old_url, new_url):
    copy_all(old_url, new_url)
    rows = fetch(new_url, "SELECT name, data_rights_agreed FROM sellers")
    assert rows == [("Kee Meng Cheng", False)]


def test_null_editorial_tags_become_empty_list(old_url, new_url):
    copy_all(old_url, new_url)
    rows = fetch(new_url, "SELECT title, tags FROM editorials ORDER BY title")
    assert rows == [("No tags", []), ("Tagged", ["ink"])]


def test_refuses_new_database_that_already_has_rows(old_url, new_url):
    copy_all(old_url, new_url)
    with pytest.raises(CopyError, match="already has rows"):
        copy_all(old_url, new_url)
    assert fetch(new_url, "SELECT count(*) FROM artworks") == [(31,)]


def test_failure_part_way_keeps_nothing(old_url, new_url):
    # An old row the new schema rejects (death before birth) stops the copy.
    with psycopg.connect(old_url) as conn:
        conn.execute('UPDATE "Artist" SET "deathYear" = 1900 WHERE "id" = %s', (A1,))
    with pytest.raises(psycopg.errors.CheckViolation):
        copy_all(old_url, new_url)
    for table in ("users", "artists", "artworks", "sellers"):
        assert fetch(new_url, f"SELECT count(*) FROM {table}") == [(0,)]


def test_old_database_is_not_changed(old_url, new_url):
    before = fetch(old_url, 'SELECT count(*) FROM "Artwork"')
    copy_all(old_url, new_url)
    assert fetch(old_url, 'SELECT count(*) FROM "Artwork"') == before
