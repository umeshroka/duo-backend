"""Tests for db/copy_from_prisma.py against a fake old (Prisma-shaped) database.

Each test gets two brand-new throwaway databases: a fake old one built from
fake_prisma_schema.sql with made-up rows, and a new one with every migration.
"""

from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import psycopg
import pytest

from conftest import throwaway_database
from copy_from_prisma import CopyError, copy_all, report_problems
from migrate import apply_migrations

FAKE_SCHEMA = Path(__file__).with_name("fake_prisma_schema.sql")
# IDs shaped like the live database's own (Decision log, 23 Dec 2026).
A1 = "1"  # first fake artist
W1 = "CC09"  # first fake artwork
U1 = "33333333-3333-4333-8333-333333333333"  # fake user
HASH = "$2b$12$abcdefghijklmnopqrstuuMadeUpHashForTestsOnly0123456789a"
WHEN = datetime(2025, 3, 1, 9, 30)  # Prisma keeps UTC with no zone


def seed(conn):
    """Made-up rows: 3 artists and 31 artworks, as in the real database.

    Sizes are in mm, as in the live "heightCm"/"widthCm" columns.
    """
    q = conn.execute
    for i, artist in enumerate([A1, None, None]):
        q('INSERT INTO "Artist" ("id","name","bio","about","nationality","birthYear","deathYear",'
          '"createdAt") VALUES (COALESCE(%s, gen_random_uuid()::text), %s, %s, %s, %s, 1950, NULL, %s)',
          (artist, f"Artist {i}", "bio", "about", "Singaporean", WHEN))
    q('INSERT INTO "Artwork" ("id","title","imageUrl","medium","category","mounting","heightCm",'
      '"widthCm","price","artistId","additionalTags","createdAt") VALUES '
      "(%s, 'Work 0', 'https://res.cloudinary.com/demo/w0.jpg', 'Paper', 'Calligraphy', 'Scroll',"
      " 1300, 600, 1200, %s, NULL, %s)", (W1, A1, WHEN))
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
    assert report["listings"] == (1, 1)  # only Work 0 has a price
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
    # Sizes 1300 x 600 mm become 130 x 60 cm; NULL tags become an empty list.
    assert row == [(A1, "Work 0", "Paper", "Calligraphy", "Scroll", [], "marketplace",
                    "display", 130, 60)]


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


# Chunk 6: sizes, SGD prices and the report of works to check by hand.

def test_unsized_works_stay_unsized(old_url, new_url):
    copy_all(old_url, new_url)
    rows = fetch(new_url, "SELECT count(*) FROM artworks WHERE height_cm IS NULL"
                 " AND width_cm IS NULL AND id <> %s", (W1,))
    assert rows == [(30,)]


def test_odd_sizes_are_only_converted_to_cm(old_url, new_url):
    with psycopg.connect(old_url) as conn:
        conn.execute('UPDATE "Artwork" SET "heightCm" = 30, "widthCm" = 15000 WHERE "id" = %s',
                     (W1,))
    copy_all(old_url, new_url)
    assert fetch(new_url, "SELECT height_cm, width_cm FROM artworks WHERE id = %s",
                 (W1,)) == [(3, 1500)]


# Chunk 7: old IDs kept, sizes divided by 10 (mm to cm).

def test_old_ids_are_kept_and_still_linked(old_url, new_url):
    copy_all(old_url, new_url)
    assert fetch(new_url, "SELECT id, artist_id FROM artworks WHERE id = 'CC09'") == [
        ("CC09", "1")]
    assert fetch(new_url, "SELECT artwork_id FROM artwork_images WHERE artwork_id = 'CC09'"
                 " UNION ALL SELECT artwork_id FROM listings"
                 " UNION ALL SELECT artwork_id FROM artwork_enquiries") == [
        ("CC09",), ("CC09",), ("CC09",)]
    assert fetch(new_url, "SELECT id FROM public_artworks WHERE id = 'CC09'") == [("CC09",)]
    # Every old ID arrives unchanged.
    old_ids = sorted(fetch(old_url, 'SELECT "id" FROM "Artwork"'))
    assert sorted(fetch(new_url, "SELECT id FROM artworks")) == old_ids


def test_mm_sizes_become_cm(old_url, new_url):
    # The live CC09 is 1,360 mm high: 136 cm, a normal size, so not reported.
    with psycopg.connect(old_url) as conn:
        conn.execute('UPDATE "Artwork" SET "heightCm" = 1360, "widthCm" = 345.5 WHERE "id" = %s',
                     (W1,))
    assert [p for p in report_problems(old_url) if p[0] == W1] == []
    copy_all(old_url, new_url)
    assert fetch(new_url, "SELECT height_cm, width_cm FROM artworks WHERE id = %s",
                 (W1,)) == [(Decimal("136.00"), Decimal("34.55"))]


# Chunk 8: couplets are copied as 2 pieces, everything else as 1.

def test_couplets_become_two_pieces_and_the_rest_one(old_url, new_url):
    with psycopg.connect(old_url) as conn:
        for title, description in [
            ("Work 0", "行书对联, ink on paper"),  # couplet
            ("Work 1", "对联"),                    # couplet
            ("Work 2", "A single scroll"),
            ("Work 3", ""),
        ]:
            conn.execute('UPDATE "Artwork" SET "description" = %s WHERE "title" = %s',
                         (description, title))
    copy_all(old_url, new_url)
    # Works 4 to 30 have no description at all.
    assert fetch(new_url, "SELECT title_en FROM artworks WHERE pieces = 2 ORDER BY title_en") == [
        ("Work 0",), ("Work 1",)]
    assert fetch(new_url, "SELECT count(*) FROM artworks WHERE pieces = 1") == [(29,)]


def test_a_couplets_size_is_not_changed_by_its_pieces(old_url, new_url):
    with psycopg.connect(old_url) as conn:
        conn.execute('UPDATE "Artwork" SET "description" = \'对联\', "heightCm" = 1360,'
                     ' "widthCm" = 330 WHERE "id" = %s', (W1,))
    copy_all(old_url, new_url)
    assert fetch(new_url, "SELECT height_cm, width_cm, pieces FROM artworks WHERE id = %s",
                 (W1,)) == [(136, 33, 2)]


def test_priced_work_gets_one_sgd_listing_from_kee_meng_cheng(old_url, new_url):
    copy_all(old_url, new_url)
    rows = fetch(new_url, "SELECT l.artwork_id::text, l.asking_price, l.currency, l.status,"
                 " s.name, l.created_at FROM listings l JOIN sellers s ON s.id = l.seller_id")
    assert rows == [(W1, 1200, "SGD", "active", "Kee Meng Cheng",
                     WHEN.replace(tzinfo=timezone.utc))]


def test_unpriced_works_get_no_listing(old_url, new_url):
    copy_all(old_url, new_url)
    rows = fetch(new_url, "SELECT count(*) FROM artworks a WHERE NOT EXISTS"
                 " (SELECT 1 FROM listings l WHERE l.artwork_id = a.id)")
    assert rows == [(30,)]


def test_report_lists_missing_and_implausible_values(old_url):
    with psycopg.connect(old_url) as conn:
        conn.execute('UPDATE "Artwork" SET "heightCm" = 45, "widthCm" = 10005, "price" = 0'
                     ' WHERE "id" = %s', (W1,))
        w1 = conn.execute('SELECT "id" FROM "Artwork" WHERE "title" = \'Work 1\'').fetchone()[0]
        conn.execute('UPDATE "Artwork" SET "heightCm" = 681.25, "widthCm" = 340, "price" = 800'
                     ' WHERE "id" = %s', (w1,))
    problems = report_problems(old_url)
    assert [p for p in problems if p[0] == W1] == [
        (W1, "Work 0", "height 4.5 cm (from 45 mm) is outside 5-1,000 cm"),
        (W1, "Work 0", "width 1000.5 cm (from 10005 mm) is outside 5-1,000 cm"),
        (W1, "Work 0", "price 0 SGD is zero or below"),
    ]
    assert [p for p in problems if p[0] == w1] == [
        (w1, "Work 1", "height 68.125 cm (from 681.25 mm) will be kept to 2 decimals")]
    # The other 29 works have no size and no price.
    assert len(problems) == 3 + 1 + 29 * 3
    assert ("no price (copied unpriced, no listing)" in
            [p[2] for p in problems if p[1] == "Work 2"])


def test_report_is_empty_when_every_work_is_sized_and_priced(old_url):
    with psycopg.connect(old_url) as conn:
        conn.execute('UPDATE "Artwork" SET "heightCm" = 1000, "widthCm" = 400, "price" = 500')
    assert report_problems(old_url) == []


def test_report_changes_nothing(old_url):
    query = 'SELECT "id", "heightCm", "widthCm", "price" FROM "Artwork" ORDER BY "id"'
    before = fetch(old_url, query)
    report_problems(old_url)
    assert fetch(old_url, query) == before


def test_size_the_new_database_rejects_stops_the_copy(old_url, new_url):
    # A zero size breaks the new height_cm > 0 rule: nothing is kept, and the
    # report names the work so Umesh can fix it by hand in the old database.
    with psycopg.connect(old_url) as conn:
        conn.execute('UPDATE "Artwork" SET "heightCm" = 0 WHERE "id" = %s', (W1,))
    assert ((W1, "Work 0", "height 0 cm (from 0 mm) is outside 5-1,000 cm")
            in report_problems(old_url))
    with pytest.raises(psycopg.errors.CheckViolation):
        copy_all(old_url, new_url)
    for table in ("artworks", "sellers", "listings"):
        assert fetch(new_url, f"SELECT count(*) FROM {table}") == [(0,)]
