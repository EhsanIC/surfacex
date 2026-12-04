"""Dashboard endpoints: programs, jobs, and subdomain results.

Every route here requires the admin session: the router carries
``require_admin`` so a new route cannot forget the check. Worker routes live
in ``worker.py`` and never share these paths.
"""

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Query

from db import database_url
from schemas import JobIn, JobOut, ProgramIn, ProgramOut, SubdomainOut
from services.auth import require_admin
from services.hostnames import in_scope, normalize_hostname, normalize_scope

router = APIRouter(tags=["dashboard"], dependencies=[Depends(require_admin)])

PROGRAM_COLUMNS = "id, name, scope, enabled_stages, created_at"
PROGRAM_KEYS = ["id", "name", "scope", "enabled_stages", "created_at"]

JOB_COLUMNS = """
    id, program_id, domain, stages, status,
    found, new, updated, dropped, error,
    started_at, finished_at, created_at
"""
JOB_KEYS = [
    "id",
    "program_id",
    "domain",
    "stages",
    "status",
    "found",
    "new",
    "updated",
    "dropped",
    "error",
    "started_at",
    "finished_at",
    "created_at",
]

# "New since last scan": first_seen at or after the latest completed scan.
# first_seen and finished_at are both now() in the same transaction, so >=
# keeps the rows from the most recent scan.
SUBDOMAIN_SQL = """
    SELECT id, hostname, sources, first_seen, last_seen, is_new
    FROM (
        SELECT s.id, s.hostname, s.sources, s.first_seen, s.last_seen,
               s.first_seen >= COALESCE(
                   (SELECT MAX(finished_at) FROM jobs
                    WHERE program_id = %s AND status = 'done'),
                   '-infinity'::timestamptz
               ) AS is_new
        FROM subdomains s
        WHERE s.program_id = %s
    ) t
    WHERE (NOT %s) OR is_new
    ORDER BY first_seen DESC, id DESC
"""
SUBDOMAIN_KEYS = ["id", "hostname", "sources", "first_seen", "last_seen", "is_new"]


def _program(row: tuple) -> dict:
    return dict(zip(PROGRAM_KEYS, row))


def _job(row: tuple) -> dict:
    return dict(zip(JOB_KEYS, row))


# --- programs -------------------------------------------------------------


@router.get("/programs", response_model=list[ProgramOut])
def list_programs() -> list[dict]:
    with psycopg.connect(database_url()) as conn, conn.cursor() as cur:
        cur.execute(f"SELECT {PROGRAM_COLUMNS} FROM programs ORDER BY id")
        rows = cur.fetchall()
    return [_program(row) for row in rows]


@router.post("/programs", status_code=201, response_model=ProgramOut)
def create_program(payload: ProgramIn) -> dict:
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="name is required")

    scope = normalize_scope(payload.scope)
    if not scope:
        raise HTTPException(
            status_code=400,
            detail="scope must contain at least one valid domain",
        )

    with psycopg.connect(database_url()) as conn, conn.cursor() as cur:
        cur.execute(
            f"""
            INSERT INTO programs (name, scope)
            VALUES (%s, %s)
            RETURNING {PROGRAM_COLUMNS}
            """,
            (name, scope),
        )
        row = cur.fetchone()
    return _program(row)


# --- jobs -----------------------------------------------------------------


@router.post("/jobs", status_code=201, response_model=JobOut)
def create_job(payload: JobIn) -> dict:
    with psycopg.connect(database_url()) as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT scope, enabled_stages FROM programs WHERE id = %s",
            (payload.program_id,),
        )
        program = cur.fetchone()
        if program is None:
            raise HTTPException(status_code=404, detail="program not found")

        scope, stages = program
        domain = normalize_hostname(payload.domain) if payload.domain else None
        if domain is None and scope:
            domain = scope[0]
        if domain is None or not in_scope(domain, scope):
            raise HTTPException(
                status_code=400, detail="domain is not in the program scope"
            )

        cur.execute(
            f"""
            INSERT INTO jobs (program_id, domain, stages)
            VALUES (%s, %s, %s)
            RETURNING {JOB_COLUMNS}
            """,
            (payload.program_id, domain, stages),
        )
        row = cur.fetchone()
    return _job(row)


@router.get("/jobs", response_model=list[JobOut])
def list_jobs() -> list[dict]:
    with psycopg.connect(database_url()) as conn, conn.cursor() as cur:
        cur.execute(f"SELECT {JOB_COLUMNS} FROM jobs ORDER BY id DESC")
        rows = cur.fetchall()
    return [_job(row) for row in rows]


@router.get("/jobs/{job_id}", response_model=JobOut)
def get_job(job_id: int) -> dict:
    with psycopg.connect(database_url()) as conn, conn.cursor() as cur:
        cur.execute(f"SELECT {JOB_COLUMNS} FROM jobs WHERE id = %s", (job_id,))
        row = cur.fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="job not found")
    return _job(row)


# --- subdomains -----------------------------------------------------------


@router.get(
    "/programs/{program_id}/subdomains",
    response_model=list[SubdomainOut],
)
def list_subdomains(
    program_id: int,
    new: bool = Query(
        default=False,
        description="Only hostnames first seen in the latest completed scan",
    ),
) -> list[dict]:
    with psycopg.connect(database_url()) as conn, conn.cursor() as cur:
        cur.execute("SELECT 1 FROM programs WHERE id = %s", (program_id,))
        if cur.fetchone() is None:
            raise HTTPException(status_code=404, detail="program not found")

        cur.execute(SUBDOMAIN_SQL, (program_id, program_id, new))
        rows = cur.fetchall()
    return [dict(zip(SUBDOMAIN_KEYS, row)) for row in rows]
