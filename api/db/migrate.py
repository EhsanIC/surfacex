"""Apply pending SQL migrations, in filename order, tracked in schema_migrations.

Each migration runs in its own transaction: it either fully applies or the
database is left untouched and the error is shown.

Usage (from api/):
    python db/migrate.py
"""

import sys
from pathlib import Path

import psycopg

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from db.settings import database_url

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"


def _migration_files() -> list[Path]:
    files = sorted(p for p in MIGRATIONS_DIR.glob("*.sql"))
    if not files:
        sys.exit(f"no migration files found in {MIGRATIONS_DIR}")
    return files


def apply_migrations(dsn: str) -> list[str]:
    """Apply unapplied migrations to ``dsn``; return their filenames.

    Also used by the test suite so ``TEST_DATABASE_URL`` cannot drift behind
    the migrations just because ``DATABASE_URL`` was migrated instead.
    """
    files = _migration_files()
    applied_now: list[str] = []

    with psycopg.connect(dsn) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    filename   TEXT PRIMARY KEY,
                    applied_at TIMESTAMPTZ NOT NULL DEFAULT now()
                )
                """
            )
            cur.execute("SELECT filename FROM schema_migrations")
            applied = {row[0] for row in cur.fetchall()}

            for f in files:
                if f.name in applied:
                    continue
                sql = f.read_text(encoding="utf-8")
                with conn.transaction():
                    cur.execute(sql)
                    cur.execute(
                        "INSERT INTO schema_migrations (filename) VALUES (%s)",
                        (f.name,),
                    )
                applied_now.append(f.name)

    return applied_now


def main() -> None:
    applied = apply_migrations(database_url())
    if not applied:
        print(
            f"up to date: {len(_migration_files())} migration(s), "
            "nothing to apply"
        )
    else:
        for filename in applied:
            print(f"applied: {filename}")
        print("done.")


if __name__ == "__main__":
    main()
