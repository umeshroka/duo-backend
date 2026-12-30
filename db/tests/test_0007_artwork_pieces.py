"""Tests for 0007: artworks record a number of pieces (2 for a couplet)."""

import shutil

import psycopg
import pytest
from psycopg import errors

from conftest import throwaway_database
from migrate import apply_migrations, migration_files

ADD_WORK = "INSERT INTO artworks (title_en, source, usage_rights) VALUES ('W', 'test', 'display')"
ADD_WORK_WITH_PIECES = (
    "INSERT INTO artworks (title_en, source, usage_rights, pieces)"
    " VALUES ('W', 'test', %s, %s) RETURNING id"
)


def test_a_work_is_one_piece_unless_told_otherwise(db):
    assert db.execute(ADD_WORK + " RETURNING pieces").fetchone() == (1,)


@pytest.mark.parametrize("pieces", [0, -1])
def test_fewer_than_one_piece_rejected(db, pieces):
    with pytest.raises(errors.CheckViolation):
        db.execute(ADD_WORK_WITH_PIECES, ("display", pieces))


def test_pieces_cannot_be_empty(db):
    with pytest.raises(errors.NotNullViolation):
        db.execute(ADD_WORK_WITH_PIECES, ("display", None))


def test_public_artworks_includes_pieces_and_still_hides_training_only(db):
    shown = db.execute(ADD_WORK_WITH_PIECES, ("display", 2)).fetchone()[0]
    db.execute(ADD_WORK_WITH_PIECES, ("training_only", 2))
    assert db.execute("SELECT id, pieces FROM public_artworks").fetchall() == [(shown, 2)]


def test_works_already_in_the_database_become_one_piece(tmp_path):
    for path in migration_files():
        if path.name < "0007":
            shutil.copy(path, tmp_path / path.name)
    with throwaway_database() as url:
        apply_migrations(url, tmp_path)
        with psycopg.connect(url) as conn:
            conn.execute(ADD_WORK)
        assert "0007_artwork_pieces.sql" in apply_migrations(url)
        with psycopg.connect(url) as conn:
            assert conn.execute("SELECT pieces FROM public_artworks").fetchall() == [(1,)]
