"""Checks on docs/museum-sources.md, the list of museums Umesh picks from.

They keep the list honest when someone edits it: every row must carry a link,
all 5 pilot artists must be covered, and every museum that holds works must
also have a row saying what it allows. They do not open the links.
"""

import re
from pathlib import Path

import pytest

DOC = Path(__file__).resolve().parents[2] / "docs" / "museum-sources.md"
ARTISTS = ["Pan Shou", "Lim Tze Peng", "Wang Siu Pick", "Tan Siah Kwee", "Tan Kian Por"]
TABLES = ["Names to search for", "Who holds what", "What each source allows"]
LINK = re.compile(r"\]\(https://[^\s]+\)")


def table_rows(text, heading):
    """Return the table under `## heading` as a list of rows of cell texts."""
    section = text.split(f"\n## {heading}\n", 1)[1].split("\n## ", 1)[0]
    lines = [line for line in section.splitlines() if line.startswith("|")]
    # The first two lines are the column names and the --- line below them.
    return [[cell.strip() for cell in line.strip("|").split("|")] for line in lines[2:]]


def rows_without_link(rows):
    return [row for row in rows if not LINK.search(row[-1])]


@pytest.mark.parametrize("heading", TABLES)
def test_every_row_is_complete_and_has_a_link(heading):
    rows = table_rows(DOC.read_text(encoding="utf-8"), heading)
    assert rows
    assert rows_without_link(rows) == []
    # An empty cell hides a gap; it must say "unknown" instead.
    assert [row for row in rows if "" in row] == []


def test_link_check_notices_a_missing_link():
    text = "\n## T\n\n| A | Link |\n| --- | --- |\n| x | [1](https://a.sg) |\n| y | none |\n"
    assert rows_without_link(table_rows(text, "T")) == [["y", "none"]]


@pytest.mark.parametrize("artist", ARTISTS)
def test_every_pilot_artist_is_covered(artist):
    text = DOC.read_text(encoding="utf-8")
    assert artist in [row[0] for row in table_rows(text, "Names to search for")]
    assert any(artist in row[1] for row in table_rows(text, "Who holds what"))


def test_every_museum_has_a_row_on_what_it_allows():
    text = DOC.read_text(encoding="utf-8")
    holders = {row[0] for row in table_rows(text, "Who holds what")}
    allows = [row[0] for row in table_rows(text, "What each source allows")]
    assert sorted(allows) == sorted(holders)
