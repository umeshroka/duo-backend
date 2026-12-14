"""One-off copy of today's Prisma tables into the new schema (P0-4, chunk 5).

    python db/copy_from_prisma.py <old-database-url> <new-database-url>

Umesh runs this; agents never point it at production. The new database must
already have every migration applied (python db/migrate.py <new-database-url>)
and hold no copied data yet. The old database is opened read-only.

Everything is copied inside one transaction. After copying, the script counts
the rows on both sides; if any count differs, nothing is kept.

Decisions applied (Decision log, 14 Dec 2026):
- one seller row for Kee Meng Cheng, who sells the existing listed works;
- each artwork's image becomes an artwork_images row with store 'cloudinary'
  and its current URL as storage_path;
- NULL editorial tags become an empty list.
Chunk 6 adds sizes, prices and listings, plus the missing-data report.
AI Playground rows (AiArtwork) are not copied: the Playground is being removed.
"""

import sys

import psycopg

SELLER_NAME = "Kee Meng Cheng"

# Each entry: (old table, new table, [(expression read from old, new column)]).
# Expressions in single quotes are fixed values written to every row.
COPIES = [
    ("User", "users", [
        ('"id"', "id"), ('"email"', "email"), ('"hashedPassword"', "hashed_password"),
        ('"firstName"', "first_name"), ('"lastName"', "last_name"),
        ('"phoneNumber"', "phone_number"), ('"createdAt"', "created_at")]),
    ("Artist", "artists", [
        ('"id"', "id"), ('"name"', "name_en"), ('"bio"', "bio"), ('"about"', "about"),
        ('"nationality"', "nationality"), ('"birthYear"', "birth_year"),
        ('"deathYear"', "death_year"), ('"isFeatured"', "is_featured"),
        ('"createdAt"', "created_at"), ('"createdAt"', "updated_at")]),
    ("Artwork", "artworks", [
        ('"id"', "id"), ('"artistId"', "artist_id"), ('"title"', "title_en"),
        ('"description"', "description"), ('"longDescription"', "long_description"),
        ('"medium"::text', "medium"), ('"category"::text', "category"),
        ('"mounting"::text', "mounting"), ('"year"', "year"),
        ("COALESCE(\"additionalTags\", '{}')", "tags"), ('"isFeatured"', "is_featured"),
        ("'marketplace'", "source"), ("'display'", "usage_rights"),
        ('"createdAt"', "created_at"), ('"createdAt"', "updated_at")]),
    ("Artwork", "artwork_images", [
        ('"id"', "artwork_id"), ("'full'", "kind"), ('"imageUrl"', "storage_path"),
        ("'cloudinary'", "store"), ("true", "is_primary"), ("'marketplace'", "source"),
        ("'display'", "usage_rights"), ('"createdAt"', "created_at")]),
    ("MediaArticle", "media_articles", [
        ('"id"', "id"), ('"artistId"', "artist_id"), ('"title"', "title"),
        ('"source"', "source"), ('"url"', "url"), ('"imageUrl"', "image_url"),
        ('"content"', "content"), ('"date"', "date"), ('"createdAt"', "created_at")]),
    ("Editorial", "editorials", [
        ('"id"', "id"), ('"title"', "title"), ('"content"', "content"),
        ('"imageUrl"', "image_url"), ('"author"', "author"),
        ("COALESCE(\"tags\", '{}')", "tags"), ('"publishedAt"', "published_at"),
        ('"createdAt"', "created_at")]),
    ("Masterclass", "masterclasses", [
        ('"id"', "id"), ('"title"', "title"), ('"description"', "description"),
        ('"imageUrl"', "image_url"), ('"createdAt"', "created_at")]),
    ("Service", "services", [
        ('"id"', "id"), ('"title"', "title"), ('"description"', "description"),
        ('"imageUrl"', "image_url"), ('"type"::text', "type"), ('"createdAt"', "created_at")]),
    ("ArtworkEnquiry", "artwork_enquiries", [
        ('"id"', "id"), ('"userId"', "user_id"), ('"artworkId"', "artwork_id"),
        ('"subject"', "subject"), ('"message"', "message"),
        ('"createdAt"', "created_at"), ('"updatedAt"', "updated_at")]),
    ("ServiceEnquiry", "service_enquiries", [
        ('"id"', "id"), ('"userId"', "user_id"), ('"serviceId"', "service_id"),
        ('"subject"', "subject"), ('"message"', "message"),
        ('"createdAt"', "created_at"), ('"updatedAt"', "updated_at")]),
    ("MasterclassEnquiry", "masterclass_enquiries", [
        ('"id"', "id"), ('"userId"', "user_id"), ('"masterclassId"', "masterclass_id"),
        ('"subject"', "subject"), ('"message"', "message"),
        ('"selectedType"', "selected_type"),
        ('"createdAt"', "created_at"), ('"updatedAt"', "updated_at")]),
]


class CopyError(Exception):
    """The copy stopped; nothing was written to the new database."""


def count(conn, table: str) -> int:
    return conn.execute(f'SELECT count(*) FROM "{table}"').fetchone()[0]


def copy_all(old_url: str, new_url: str) -> list[tuple[str, int, int]]:
    """Copy every table; return (new table, old count, new count) for each."""
    with psycopg.connect(old_url) as old, psycopg.connect(new_url) as new:
        old.read_only = True
        # Prisma stores UTC times without a zone; read and write them as UTC.
        old.execute("SET TIME ZONE 'UTC'")
        new.execute("SET TIME ZONE 'UTC'")

        not_empty = [t for _, t, _ in COPIES if count(new, t) > 0]
        if count(new, "sellers") > 0:
            not_empty.append("sellers")
        if not_empty:
            raise CopyError(f"new database already has rows in: {', '.join(not_empty)}")

        for old_table, new_table, columns in COPIES:
            reads = ", ".join(expr for expr, _ in columns)
            names = ", ".join(col for _, col in columns)
            slots = ", ".join(["%s"] * len(columns))
            rows = old.execute(f'SELECT {reads} FROM "{old_table}"').fetchall()
            with new.cursor() as cur:
                cur.executemany(f"INSERT INTO {new_table} ({names}) VALUES ({slots})", rows)

        new.execute("INSERT INTO sellers (name) VALUES (%s)", (SELLER_NAME,))

        report = [(t, count(old, o), count(new, t)) for o, t, _ in COPIES]
        report.append(("sellers", 1, count(new, "sellers")))
        wrong = [r for r in report if r[1] != r[2]]
        if wrong:
            new.rollback()
            raise CopyError(f"counts differ, nothing kept: {wrong}")
        new.commit()
    return report


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: python db/copy_from_prisma.py <old-database-url> <new-database-url>")
    try:
        result = copy_all(sys.argv[1], sys.argv[2])
    except (CopyError, psycopg.Error) as err:
        sys.exit(f"copy stopped, nothing kept: {err}")
    print(f"{'table':<24}{'old':>6}{'new':>6}")
    for table, old_n, new_n in result:
        print(f"{table:<24}{old_n:>6}{new_n:>6}")
    print("counts match; copy committed")
