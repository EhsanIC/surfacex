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


def main() -> None:
    files = sorted(p for p in MIGRATIONS_DIR.glob("*.sql"))
    if not files:
        sys.exit(f"no migration files found in {MIGRATIONS_DIR}")

    with psycopg.connect(database_url()) as conn:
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

            pending = [f for f in files if f.name not in applied]
            if not pending:
                print(f"up to date: {len(files)} migration(s), nothing to apply")
                return

            for f in pending:
                sql = f.read_text(encoding="utf-8")
                with conn.transaction():
                    cur.execute(sql)
                    cur.execute(
                        "INSERT INTO schema_migrations (filename) VALUES (%s)",
                        (f.name,),
                    )
                print(f"applied: {f.name}")

    print("done.")


if __name__ == "__main__":
    main()
