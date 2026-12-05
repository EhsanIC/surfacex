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

DEFAULT_PAGE_SIZE = 50
MAX_PAGE_SIZE = 200

# "New since last scan" compares the job that first found the hostname with
# the latest completed job for that domain, instead of comparing timestamps.
# That keeps the answer stable even if results and "done" land in separate
# transactions, and a scan of one scope domain does not reset another's.
SUBDOMAIN_SQL = """
    WITH latest AS (
        SELECT DISTINCT ON (domain) id
        FROM jobs
        WHERE program_id = %s AND status = 'done'
        ORDER BY domain, finished_at DESC NULLS LAST, id DESC
    )
    SELECT s.id, s.hostname, s.sources, s.first_seen, s.last_seen,
           COALESCE(s.first_seen_job_id IN (SELECT id FROM latest), false)
               AS is_new
    FROM subdomains s
    WHERE s.program_id = %s
      AND (NOT %s OR s.first_seen_job_id IN (SELECT id FROM latest))
    ORDER BY s.first_seen DESC, s.id DESC
    LIMIT %s OFFSET %s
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
    try:
        with psycopg.connect(database_url()) as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT scope, enabled_stages FROM programs WHERE id = %s",
                (payload.program_id,),
            )
            program = cur.fetchone()
            if program is None:
                raise HTTPException(status_code=404, detail="program not found")

            scope, stages = program
            if payload.domain:
                domain = normalize_hostname(payload.domain)
                if domain is None:
                    raise HTTPException(status_code=400, detail="invalid domain")
            elif scope:
                domain = scope[0]
            else:
                raise HTTPException(status_code=400, detail="program has no scope")

            if not in_scope(domain, scope):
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
    except psycopg.errors.UniqueViolation:
        # Partial unique index on (program_id, domain) for pending/running jobs.
        raise HTTPException(
            status_code=409,
            detail="a pending or running job already exists for this domain",
        ) from None
    return _job(row)


@router.get("/jobs", response_model=list[JobOut])
def list_jobs(
    program_id: int | None = Query(
        default=None, description="Only jobs for this program"
    ),
    limit: int = Query(default=DEFAULT_PAGE_SIZE, ge=1, le=MAX_PAGE_SIZE),
    offset: int = Query(default=0, ge=0),
) -> list[dict]:
    where = ""
    params: list = []
    if program_id is not None:
        where = "WHERE program_id = %s"
        params.append(program_id)
    params.extend([limit, offset])

    with psycopg.connect(database_url()) as conn, conn.cursor() as cur:
        cur.execute(
            f"""
            SELECT {JOB_COLUMNS} FROM jobs
            {where}
            ORDER BY id DESC
            LIMIT %s OFFSET %s
            """,
            params,
        )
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
        description=(
            "Only hostnames first seen by the latest completed scan of their domain"
        ),
    ),
    limit: int = Query(default=DEFAULT_PAGE_SIZE, ge=1, le=MAX_PAGE_SIZE),
    offset: int = Query(default=0, ge=0),
) -> list[dict]:
    with psycopg.connect(database_url()) as conn, conn.cursor() as cur:
        cur.execute("SELECT 1 FROM programs WHERE id = %s", (program_id,))
        if cur.fetchone() is None:
            raise HTTPException(status_code=404, detail="program not found")

        cur.execute(SUBDOMAIN_SQL, (program_id, program_id, new, limit, offset))
        rows = cur.fetchall()
    return [dict(zip(SUBDOMAIN_KEYS, row)) for row in rows]
