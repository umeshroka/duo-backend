"""Apply the SQL files in db/migrations to a Postgres database, in name order.

Each file runs once; applied file names are recorded in schema_migrations.

    python db/migrate.py postgresql://postgres:postgres@localhost:5432/duo_dev

Use a local or throwaway database. Never point this at production from an
agent session.
"""

import sys
from pathlib import Path

import psycopg

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"


def migration_files(directory: Path = MIGRATIONS_DIR) -> list[Path]:
    return sorted(directory.glob("[0-9][0-9][0-9][0-9]_*.sql"))


def apply_migrations(conninfo: str, directory: Path = MIGRATIONS_DIR) -> list[str]:
    """Apply pending migrations; return the names applied in this call."""
    applied_now = []
    with psycopg.connect(conninfo, autocommit=True) as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations ("
            " name text PRIMARY KEY,"
            " applied_at timestamptz NOT NULL DEFAULT now())"
        )
        done = {row[0] for row in conn.execute("SELECT name FROM schema_migrations")}
        for path in migration_files(directory):
            if path.name in done:
                continue
            with conn.transaction():
                conn.execute(path.read_text(encoding="utf-8"))
                conn.execute(
                    "INSERT INTO schema_migrations (name) VALUES (%s)", (path.name,)
                )
            applied_now.append(path.name)
    return applied_now


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python db/migrate.py <database-url>")
    for name in apply_migrations(sys.argv[1]):
        print(f"applied {name}")
