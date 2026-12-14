import psycopg
import pytest
from psycopg import errors

from migrate import apply_migrations, migration_files


def add_artist(db, name_en="Test Artist"):
    return db.execute(
        "INSERT INTO artists (name_en) VALUES (%s) RETURNING id", (name_en,)
    ).fetchone()[0]


def add_artwork(db, artist_id, usage_rights="display", **extra):
    cols = {
        "artist_id": artist_id,
        "title_en": "Test Work",
        "source": "test",
        "usage_rights": usage_rights,
        **extra,
    }
    names = ", ".join(cols)
    marks = ", ".join(["%s"] * len(cols))
    return db.execute(
        f"INSERT INTO artworks ({names}) VALUES ({marks}) RETURNING id",
        list(cols.values()),
    ).fetchone()[0]


def add_image(db, artwork_id, usage_rights="display", kind="full", is_primary=False):
    return db.execute(
        "INSERT INTO artwork_images"
        " (artwork_id, kind, storage_path, store, is_primary, source, usage_rights)"
        " VALUES (%s, %s, 'path/x.jpg', 'supabase', %s, 'test', %s) RETURNING id",
        (artwork_id, kind, is_primary, usage_rights),
    ).fetchone()[0]


def must_fail(db, error, statement, params=()):
    with pytest.raises(error), db.transaction():
        db.execute(statement, params)


# --- applying migrations -------------------------------------------------


def test_all_migrations_recorded_and_reapply_is_a_no_op(migrated_db_url):
    expected = [p.name for p in migration_files()]
    assert "0001_catalogue_core.sql" in expected
    with psycopg.connect(migrated_db_url) as conn:
        recorded = [
            r[0]
            for r in conn.execute("SELECT name FROM schema_migrations ORDER BY name")
        ]
    assert recorded == expected
    assert apply_migrations(migrated_db_url) == []


def test_core_tables_exist(db):
    rows = db.execute(
        "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'"
    ).fetchall()
    names = {r[0] for r in rows}
    assert {
        "artists",
        "artworks",
        "artwork_images",
        "public_artworks",
        "public_artwork_images",
    } <= names


@pytest.mark.parametrize("table", ["artworks", "artwork_images"])
def test_data_rights_columns_are_required(db, table):
    rows = db.execute(
        "SELECT column_name, is_nullable FROM information_schema.columns WHERE table_name = %s",
        (table,),
    ).fetchall()
    cols = dict(rows)
    assert cols["source"] == "NO"
    assert cols["usage_rights"] == "NO"
    assert "source_url" in cols


# --- artists -------------------------------------------------------------


def test_artist_needs_a_name_in_some_language(db):
    must_fail(
        db, errors.CheckViolation, "INSERT INTO artists (nationality) VALUES ('SG')"
    )
    db.execute("INSERT INTO artists (name_zh) VALUES ('無名')")


def test_artist_birth_before_death(db):
    must_fail(
        db,
        errors.CheckViolation,
        "INSERT INTO artists (name_en, birth_year, death_year) VALUES ('A', 1950, 1900)",
    )


# --- artworks ------------------------------------------------------------


def test_artwork_defaults(db):
    artwork_id = add_artwork(db, add_artist(db))
    status, tags, featured = db.execute(
        "SELECT verification_status, tags, is_featured FROM artworks WHERE id = %s",
        (artwork_id,),
    ).fetchone()
    assert status == "unverified"
    assert tags == []
    assert featured is False


def test_artwork_may_have_unknown_artist(db):
    add_artwork(db, None)


def test_artwork_rejects_unknown_usage_rights(db):
    artist_id = add_artist(db)
    with pytest.raises(errors.CheckViolation), db.transaction():
        add_artwork(db, artist_id, usage_rights="public")


def test_artwork_requires_source(db):
    must_fail(
        db,
        errors.NotNullViolation,
        "INSERT INTO artworks (title_en, usage_rights) VALUES ('X', 'display')",
    )


def test_artwork_needs_a_title(db):
    must_fail(
        db,
        errors.CheckViolation,
        "INSERT INTO artworks (source, usage_rights) VALUES ('test', 'display')",
    )


@pytest.mark.parametrize(
    "script", ["seal", "clerical", "regular", "running", "cursive"]
)
def test_artwork_accepts_the_five_scripts(db, script):
    add_artwork(db, add_artist(db), script=script)


def test_artwork_rejects_other_script(db):
    artist_id = add_artist(db)
    with pytest.raises(errors.CheckViolation), db.transaction():
        add_artwork(db, artist_id, script="italic")


@pytest.mark.parametrize("column", ["height_cm", "width_cm"])
def test_artwork_dimensions_positive(db, column):
    artist_id = add_artist(db)
    with pytest.raises(errors.CheckViolation), db.transaction():
        add_artwork(db, artist_id, **{column: 0})


def test_artist_with_works_cannot_be_deleted(db):
    artist_id = add_artist(db)
    add_artwork(db, artist_id)
    must_fail(
        db,
        errors.ForeignKeyViolation,
        "DELETE FROM artists WHERE id = %s",
        (artist_id,),
    )


# --- images --------------------------------------------------------------


def test_image_kind_checked(db):
    artwork_id = add_artwork(db, add_artist(db))
    with pytest.raises(errors.CheckViolation), db.transaction():
        add_image(db, artwork_id, kind="thumbnail")


def test_one_primary_image_per_work(db):
    artwork_id = add_artwork(db, add_artist(db))
    add_image(db, artwork_id, is_primary=True)
    add_image(db, artwork_id, is_primary=False)
    with pytest.raises(errors.UniqueViolation), db.transaction():
        add_image(db, artwork_id, is_primary=True)


def test_images_deleted_with_their_work(db):
    artwork_id = add_artwork(db, add_artist(db))
    add_image(db, artwork_id)
    db.execute("DELETE FROM artworks WHERE id = %s", (artwork_id,))
    count = db.execute(
        "SELECT count(*) FROM artwork_images WHERE artwork_id = %s", (artwork_id,)
    ).fetchone()[0]
    assert count == 0


# --- public views never expose training_only rows ------------------------


def test_public_views_hide_training_only(db):
    artist_id = add_artist(db)
    shown = add_artwork(db, artist_id, "display")
    hidden = add_artwork(db, artist_id, "training_only")
    shown_img = add_image(db, shown, "display")
    add_image(db, shown, "training_only", kind="detail")
    add_image(db, hidden, "display")  # display image of a training_only work

    works = {r[0] for r in db.execute("SELECT id FROM public_artworks")}
    images = {r[0] for r in db.execute("SELECT id FROM public_artwork_images")}
    assert shown in works and hidden not in works
    assert images == {shown_img}
