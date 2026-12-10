"""Seed one program and one pending test job, for the first end-to-end test.

Idempotent: safe to run more than once. If the program already exists it is
reused; a pending job is only created when no pending job exists for the domain.

Usage (from api/):
    python db/seed.py
"""

import sys
from pathlib import Path

import psycopg

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from db.settings import database_url

# Small test target. example.com is reserved for documentation, so scanning
# it is safe and expected to return few or no subdomains.
PROGRAM_NAME = "Example Test Program"
SCOPE = ["example.com"]
PROGRAM_STAGES = ["subdomains", "dns"]
JOB_STAGES = ["subdomains"]
DOMAIN = "example.com"


def main() -> None:
    with psycopg.connect(database_url()) as conn:
        with conn.cursor() as cur:
            # Program: reuse if it already exists.
            cur.execute(
                """
                SELECT id FROM programs WHERE name = %s
                """,
                (PROGRAM_NAME,),
            )
            row = cur.fetchone()
            if row:
                program_id = row[0]
                print(f"program already exists: id={program_id} name={PROGRAM_NAME!r}")
            else:
                cur.execute(
                    """
                    INSERT INTO programs (name, scope, enabled_stages)
                    VALUES (%s, %s, %s)
                    RETURNING id
                    """,
                    (PROGRAM_NAME, SCOPE, PROGRAM_STAGES),
                )
                program_id = cur.fetchone()[0]
                print(f"program created: id={program_id} name={PROGRAM_NAME!r}")

            # Job: only queue one if there is no pending job for this domain.
            cur.execute(
                """
                SELECT id FROM jobs
                WHERE program_id = %s AND domain = %s AND status = 'pending'
                """,
                (program_id, DOMAIN),
            )
            row = cur.fetchone()
            if row:
                print(f"pending job already exists: id={row[0]}")
            else:
                cur.execute(
                    """
                    INSERT INTO jobs (program_id, domain, stages)
                    VALUES (%s, %s, %s)
                    RETURNING id
                    """,
                    (program_id, DOMAIN, JOB_STAGES),
                )
                job_id = cur.fetchone()[0]
                print(f"pending job created: id={job_id} domain={DOMAIN!r}")

    print("done.")


if __name__ == "__main__":
    main()
