"""Dashboard endpoints: programs, jobs, and subdomain results.

Every route here requires the admin session: the router carries
``require_admin`` so a new route cannot forget the check. Worker routes live
in ``worker.py`` and never share these paths.
"""

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Query, Response

from db import connection
from schemas import (
    DnsSummaryOut,
    HttpServiceOut,
    JobIn,
    JobOut,
    ProgramIn,
    ProgramOut,
    ProgramScopeIn,
    SubdomainOut,
)
from services.auth import require_admin
from services.hostnames import in_scope, normalize_hostname, normalize_scope

router = APIRouter(tags=["dashboard"], dependencies=[Depends(require_admin)])

PROGRAM_COLUMNS = "id, name, scope, enabled_stages, created_at"
PROGRAM_KEYS = ["id", "name", "scope", "enabled_stages", "created_at"]

# Jobs always carry the program name, so the dashboard can render a jobs table
# without a second /programs request (one query instead of two round trips).
JOB_COLUMNS = """
    j.id, j.program_id, p.name AS program_name, j.domain, j.stages, j.status,
    j.found, j.new, j.updated, j.dropped,
    j.newly_resolved, j.no_longer_resolving, j.error,
    j.started_at, j.finished_at, j.created_at
"""
JOB_KEYS = [
    "id",
    "program_id",
    "program_name",
    "domain",
    "stages",
    "status",
    "found",
    "new",
    "updated",
    "dropped",
    "newly_resolved",
    "no_longer_resolving",
    "error",
    "started_at",
    "finished_at",
    "created_at",
]

# INSERT ... RETURNING can only see the jobs row, so the name is added after.
JOB_RETURNING = """
    id, program_id, domain, stages, status,
    found, new, updated, dropped,
    newly_resolved, no_longer_resolving, error,
    started_at, finished_at, created_at
"""
JOB_RETURNING_KEYS = [key for key in JOB_KEYS if key != "program_name"]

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
        WHERE program_id = %s
          AND status = 'done'
          AND 'subdomains' = ANY(stages)
        ORDER BY domain, finished_at DESC NULLS LAST, id DESC
    )
    SELECT s.id, s.hostname, s.sources,
           s.ips, s.cname, s.resolved, s.last_resolved_at, s.dns_checked_at,
           s.first_seen, s.last_seen,
           COALESCE(s.first_seen_job_id IN (SELECT id FROM latest), false)
               AS is_new
    FROM subdomains s
    WHERE s.program_id = %s
      AND (NOT %s OR s.first_seen_job_id IN (SELECT id FROM latest))
    ORDER BY s.first_seen DESC, s.id DESC
    LIMIT %s OFFSET %s
"""
SUBDOMAIN_KEYS = [
    "id",
    "hostname",
    "sources",
    "ips",
    "cname",
    "resolved",
    "last_resolved_at",
    "dns_checked_at",
    "first_seen",
    "last_seen",
    "is_new",
]


def _program(row: tuple) -> dict:
    return dict(zip(PROGRAM_KEYS, row))


def _job(row: tuple) -> dict:
    return dict(zip(JOB_KEYS, row))


# --- programs -------------------------------------------------------------


@router.get("/programs", response_model=list[ProgramOut])
def list_programs() -> list[dict]:
    with connection() as conn, conn.cursor() as cur:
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

    with connection() as conn, conn.cursor() as cur:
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


@router.put("/programs/{program_id}/scope", response_model=ProgramOut)
def replace_program_scope(program_id: int, payload: ProgramScopeIn) -> dict:
    """Replace a program's scope from the editable list on its page.

    Order is preserved: ``scope[0]`` is the default domain when a job omits
    one, so re-sorting the list would silently change that default.
    """
    entries = [entry.strip() for entry in payload.domains if entry.strip()]
    invalid = sorted(
        {entry for entry in entries if normalize_hostname(entry) is None}
    )
    if invalid:
        shown = ", ".join(invalid[:10])
        if len(invalid) > 10:
            shown += f" (+{len(invalid) - 10} more)"
        raise HTTPException(
            status_code=400, detail=f"invalid domain(s): {shown}"
        )

    scope = normalize_scope(entries)
    if not scope:
        raise HTTPException(
            status_code=400,
            detail="scope must contain at least one valid domain",
        )

    with connection() as conn, conn.cursor() as cur:
        cur.execute(
            f"""
            UPDATE programs
            SET scope = %s
            WHERE id = %s
            RETURNING {PROGRAM_COLUMNS}
            """,
            (scope, program_id),
        )
        row = cur.fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="program not found")
    return _program(row)


# --- jobs -----------------------------------------------------------------

SUPPORTED_STAGES = {"subdomains", "dns", "http"}


def _validate_stage(stage: str, enabled: list[str]) -> list[str]:
    """One stage per job; the queue selector decides which one."""
    if stage not in SUPPORTED_STAGES:
        raise HTTPException(
            status_code=400, detail=f"unsupported stage: {stage}"
        )
    if stage not in enabled:
        raise HTTPException(
            status_code=400,
            detail=f"stage {stage!r} is not enabled for this program",
        )
    return [stage]


@router.post("/jobs", status_code=201, response_model=JobOut)
def create_job(payload: JobIn) -> dict:
    try:
        with connection() as conn, conn.cursor() as cur:
            # Read the scope and insert under one transaction so a concurrent
            # scope edit cannot land between the check and the job.
            with conn.transaction():
                cur.execute(
                    "SELECT name, scope, enabled_stages FROM programs WHERE id = %s",
                    (payload.program_id,),
                )
                program = cur.fetchone()
                if program is None:
                    raise HTTPException(status_code=404, detail="program not found")

                program_name, scope, enabled_stages = program
                stages = _validate_stage(payload.stage, enabled_stages)

                if payload.domain:
                    domain = normalize_hostname(payload.domain)
                    if domain is None:
                        raise HTTPException(status_code=400, detail="invalid domain")
                elif scope:
                    domain = scope[0]
                else:
                    raise HTTPException(
                        status_code=400, detail="program has no scope"
                    )

                if not in_scope(domain, scope):
                    raise HTTPException(
                        status_code=400, detail="domain is not in the program scope"
                    )

                cur.execute(
                    f"""
                    INSERT INTO jobs (program_id, domain, stages)
                    VALUES (%s, %s, %s)
                    RETURNING {JOB_RETURNING}
                    """,
                    (payload.program_id, domain, stages),
                )
                row = cur.fetchone()
    except psycopg.errors.UniqueViolation:
        # Partial unique index on (program_id, domain, stages) for active jobs.
        raise HTTPException(
            status_code=409,
            detail=(
                "a pending or running job already exists for this domain "
                "and stage"
            ),
        ) from None

    job = dict(zip(JOB_RETURNING_KEYS, row))
    job["program_name"] = program_name
    return job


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
        where = "WHERE j.program_id = %s"
        params.append(program_id)
    params.extend([limit, offset])

    with connection() as conn, conn.cursor() as cur:
        cur.execute(
            f"""
            SELECT {JOB_COLUMNS}
            FROM jobs j
            JOIN programs p ON p.id = j.program_id
            {where}
            ORDER BY j.id DESC
            LIMIT %s OFFSET %s
            """,
            params,
        )
        rows = cur.fetchall()
    return [_job(row) for row in rows]


@router.get("/jobs/{job_id}", response_model=JobOut)
def get_job(job_id: int) -> dict:
    with connection() as conn, conn.cursor() as cur:
        cur.execute(
            f"""
            SELECT {JOB_COLUMNS}
            FROM jobs j
            JOIN programs p ON p.id = j.program_id
            WHERE j.id = %s
            """,
            (job_id,),
        )
        row = cur.fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="job not found")
    return _job(row)


@router.delete("/jobs/{job_id}", status_code=204)
def delete_job(job_id: int) -> Response:
    """Remove a pending job before the worker claims it.

    The DELETE only matches pending rows, so a job claimed between the
    dashboard render and this request is left running and reported as 409.
    Finished jobs are kept: subdomains.first_seen_job_id references them for
    the "new since last scan" calculation.
    """
    with connection() as conn, conn.cursor() as cur:
        cur.execute(
            """
            DELETE FROM jobs
            WHERE id = %s AND status = 'pending'
            RETURNING id
            """,
            (job_id,),
        )
        if cur.fetchone() is not None:
            return Response(status_code=204)

        cur.execute("SELECT status FROM jobs WHERE id = %s", (job_id,))
        row = cur.fetchone()

    if row is None:
        raise HTTPException(status_code=404, detail="job not found")
    raise HTTPException(
        status_code=409,
        detail=f"only pending jobs can be removed (job is {row[0]})",
    )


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
    with connection() as conn, conn.cursor() as cur:
        cur.execute("SELECT 1 FROM programs WHERE id = %s", (program_id,))
        if cur.fetchone() is None:
            raise HTTPException(status_code=404, detail="program not found")

        cur.execute(SUBDOMAIN_SQL, (program_id, program_id, new, limit, offset))
        rows = cur.fetchall()
    return [dict(zip(SUBDOMAIN_KEYS, row)) for row in rows]


# --- HTTP services --------------------------------------------------------

HTTP_SERVICE_COLUMNS = """
    id, hostname, port, scheme, url, final_url, status_code, title, tech,
    headers, favicon, body_hash, wildcard, stale, first_seen, last_seen,
    last_checked_at
"""
HTTP_SERVICE_KEYS = [
    "id",
    "hostname",
    "port",
    "scheme",
    "url",
    "final_url",
    "status_code",
    "title",
    "tech",
    "headers",
    "favicon",
    "body_hash",
    "wildcard",
    "stale",
    "first_seen",
    "last_seen",
    "last_checked_at",
]


@router.get(
    "/programs/{program_id}/http",
    response_model=list[HttpServiceOut],
)
def list_http_services(
    program_id: int,
    stale: bool | None = Query(
        default=None,
        description="Filter to live (false) or stale (true) services",
    ),
    limit: int = Query(default=DEFAULT_PAGE_SIZE, ge=1, le=MAX_PAGE_SIZE),
    offset: int = Query(default=0, ge=0),
) -> list[dict]:
    """Stored web services for a program, newest check first."""
    where = ""
    params: list = [program_id]
    if stale is not None:
        where = "AND stale = %s"
        params.append(stale)
    params.extend([limit, offset])

    with connection() as conn, conn.cursor() as cur:
        cur.execute("SELECT 1 FROM programs WHERE id = %s", (program_id,))
        if cur.fetchone() is None:
            raise HTTPException(status_code=404, detail="program not found")

        cur.execute(
            f"""
            SELECT {HTTP_SERVICE_COLUMNS}
            FROM http_services
            WHERE program_id = %s {where}
            ORDER BY hostname, port
            LIMIT %s OFFSET %s
            """,
            params,
        )
        rows = cur.fetchall()
    return [dict(zip(HTTP_SERVICE_KEYS, row)) for row in rows]


# --- DNS summary ----------------------------------------------------------


@router.get(
    "/programs/{program_id}/dns-summary",
    response_model=DnsSummaryOut,
)
def get_dns_summary(program_id: int) -> dict:
    """Program-level DNS totals plus the latest completed DNS job's deltas."""
    with connection() as conn, conn.cursor() as cur:
        cur.execute("SELECT 1 FROM programs WHERE id = %s", (program_id,))
        if cur.fetchone() is None:
            raise HTTPException(status_code=404, detail="program not found")

        cur.execute(
            """
            SELECT count(*),
                   count(*) FILTER (WHERE resolved),
                   count(*) FILTER (
                       WHERE dns_checked_at IS NOT NULL AND NOT resolved
                   ),
                   count(*) FILTER (WHERE dns_checked_at IS NULL),
                   max(last_resolved_at)
            FROM subdomains
            WHERE program_id = %s
            """,
            (program_id,),
        )
        total, resolved, unresolved, unchecked, last_resolved_at = cur.fetchone()

        cur.execute(
            """
            SELECT newly_resolved, no_longer_resolving, finished_at, error
            FROM jobs
            WHERE program_id = %s
              AND status = 'done'
              AND 'dns' = ANY(stages)
            ORDER BY finished_at DESC NULLS LAST, id DESC
            LIMIT 1
            """,
            (program_id,),
        )
        latest = cur.fetchone()

    newly_resolved = no_longer_resolving = last_scan_at = last_error = None
    if latest is not None:
        newly_resolved, no_longer_resolving, last_scan_at, last_error = latest

    return {
        "total": total,
        "resolved": resolved,
        "unresolved": unresolved,
        "unchecked": unchecked,
        "newly_resolved": newly_resolved,
        "no_longer_resolving": no_longer_resolving,
        "last_scan_at": last_scan_at,
        "last_resolved_at": last_resolved_at,
        "last_error": last_error,
    }
