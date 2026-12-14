"""Dashboard endpoints: programs, jobs, and subdomain results.

Every route here requires the admin session: the router carries
``require_admin`` so a new route cannot forget the check. Worker routes live
in ``worker.py`` and never share these paths.
"""

import csv
import io
from datetime import datetime

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import StreamingResponse

from db import connection
from db.settings import (
    CHANGE_EVENT_RETENTION_DAYS,
    EXPORT_MAX_ROWS,
    HTTP_DNS_RECENCY_DAYS,
)
from schemas import (
    STAGE_ORDER,
    ChangeAckIn,
    ChangeAckOut,
    ChangeCountsOut,
    ChangeListOut,
    DataCountsOut,
    DataServiceOut,
    DataRowOut,
    DnsSummaryOut,
    HttpServiceOut,
    HttpSummaryOut,
    JobIn,
    JobOut,
    ProgramIn,
    ProgramOut,
    ProgramScopeIn,
    ProgramSettingsIn,
    SubdomainOut,
)
from services import rate_limit
from services.auth import require_admin
from services.hostnames import in_scope, normalize_hostname, normalize_scope
from services.search_query import SearchSyntaxError, parse_search_query

router = APIRouter(tags=["dashboard"], dependencies=[Depends(require_admin)])

PROGRAM_COLUMNS = (
    "id, name, scope, enabled_stages, created_at, "
    "ports_authorized, port_profile, tls_enabled"
)
PROGRAM_KEYS = [
    "id",
    "name",
    "scope",
    "enabled_stages",
    "created_at",
    "ports_authorized",
    "port_profile",
    "tls_enabled",
]

# Jobs always carry the program name, so the dashboard can render a jobs table
# without a second /programs request (one query instead of two round trips).
JOB_COLUMNS = """
    j.id, j.program_id, p.name AS program_name, j.domain, j.stages,
    j.remaining_stages, j.status,
    j.found, j.new, j.updated, j.dropped,
    j.newly_resolved, j.no_longer_resolving, j.checked, j.responded, j.error,
    j.started_at, j.finished_at, j.created_at
"""
JOB_KEYS = [
    "id",
    "program_id",
    "program_name",
    "domain",
    "stages",
    "remaining_stages",
    "status",
    "found",
    "new",
    "updated",
    "dropped",
    "newly_resolved",
    "no_longer_resolving",
    "checked",
    "responded",
    "error",
    "started_at",
    "finished_at",
    "created_at",
]

# INSERT ... RETURNING can only see the jobs row, so the name is added after.
JOB_RETURNING = """
    id, program_id, domain, stages, remaining_stages, status,
    found, new, updated, dropped,
    newly_resolved, no_longer_resolving, checked, responded, error,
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
      AND (%s = '' OR s.hostname ILIKE '%%' || %s || '%%')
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

# Inventory across every program: one row per hostname, with its DNS state and
# all stored web services folded into a JSON array. Later stages (ports, ...)
# can add fields to the row without turning a host into multiple inventory rows.
DATA_SQL = """
    SELECT s.id, s.program_id, p.name AS program_name, s.hostname,
           s.sources, s.ips, s.cname, s.resolved,
           s.dns_checked_at, s.last_resolved_at, s.first_seen, s.last_seen,
           COALESCE(
               s.first_seen_job_id = (
                   SELECT j.id FROM jobs j
                   WHERE j.program_id = s.program_id
                     AND 'subdomains' = ANY(j.stages)
                     AND j.status = 'done'
                   ORDER BY j.finished_at DESC NULLS LAST, j.id DESC
                   LIMIT 1
               ),
               false
           ) AS is_new,
           EXISTS (
               SELECT 1 FROM changes c
               WHERE c.program_id = s.program_id
                 AND c.hostname = s.hostname
                 AND c.acknowledged_at IS NULL
           ) AS has_unacked_changes,
           COALESCE(
               jsonb_agg(
                   jsonb_build_object(
                       'port', h.port,
                       'scheme', h.scheme,
                       'url', h.url,
                       'final_url', h.final_url,
                       'status_code', h.status_code,
                       'title', h.title,
                       'tech', h.tech,
                       'wildcard', h.wildcard,
                       'stale', h.stale,
                       'headers', h.headers,
                       'favicon', h.favicon,
                       'content_length', h.content_length,
                       'redirects_to_sibling', h.redirects_to_sibling,
                       'is_new', COALESCE(
                           h.first_seen_job_id = (
                               SELECT j.id FROM jobs j
                               WHERE j.program_id = h.program_id
                                 AND 'http' = ANY(j.stages)
                                 AND j.status = 'done'
                               ORDER BY j.id DESC
                               LIMIT 1
                           ),
                           false
                       ),
                       'changed', COALESCE(
                           h.changed AND h.last_job_id = (
                               SELECT j.id FROM jobs j
                               WHERE j.program_id = h.program_id
                                 AND 'http' = ANY(j.stages)
                                 AND j.status = 'done'
                               ORDER BY j.id DESC
                               LIMIT 1
                           ),
                           false
                       ),
                       'last_checked_at', h.last_checked_at,
                       'tls_subject_dn', h.tls_subject_dn,
                       'tls_issuer_dn', h.tls_issuer_dn,
                       'tls_sans', h.tls_sans,
                       'tls_not_before', h.tls_not_before,
                       'tls_not_after', h.tls_not_after,
                       'tls_fingerprint_sha256', h.tls_fingerprint_sha256,
                       'tls_self_signed', h.tls_self_signed,
                       'tls_mismatched', h.tls_mismatched
                   )
                   ORDER BY h.port
               ) FILTER (WHERE h.id IS NOT NULL),
               '[]'::jsonb
           ) AS http,
           COALESCE(
               (
                   SELECT jsonb_agg(
                       jsonb_build_object(
                           'ip', op.ip,
                           'port', op.port,
                           'protocol', op.protocol,
                           'is_cdn', op.is_cdn,
                           'first_seen', op.first_seen,
                           'last_seen', op.last_seen,
                           'last_checked_at', op.last_checked_at
                       )
                       ORDER BY op.ip, op.port
                   )
                   FROM open_ports op
                   WHERE op.program_id = s.program_id
                     AND op.ip = ANY(s.ips)
               ),
               '[]'::jsonb
           ) AS ports
    FROM subdomains s
    JOIN programs p ON p.id = s.program_id
    LEFT JOIN http_services h
           ON h.program_id = s.program_id
          AND h.hostname = s.hostname
    {where}
    GROUP BY s.id, p.name
    ORDER BY s.hostname ASC, s.id ASC
    LIMIT %s OFFSET %s
"""
DATA_KEYS = [
    "id",
    "program_id",
    "program_name",
    "hostname",
    "sources",
    "ips",
    "cname",
    "resolved",
    "dns_checked_at",
    "last_resolved_at",
    "first_seen",
    "last_seen",
    "is_new",
    "has_unacked_changes",
    "http",
    "ports",
]

# "Live web" is strict: at least one stored HTTP service is currently
# answering (not stale — stale means the last 3 HTTP checks failed). Pending
# (never DNS-checked) is its own view, never counted as live.
HAS_HTTP_SQL = (
    "EXISTS (SELECT 1 FROM http_services x "
    "WHERE x.program_id = s.program_id AND x.hostname = s.hostname)"
)
LIVE_SQL = (
    "EXISTS (SELECT 1 FROM http_services x "
    "WHERE x.program_id = s.program_id AND x.hostname = s.hostname "
    "AND NOT x.stale)"
)
PENDING_SQL = "s.dns_checked_at IS NULL"


def _parse_q(text: str | None):
    """Parse the dashboard ``q`` string; syntax errors become friendly 400s."""
    try:
        return parse_search_query(text or "")
    except SearchSyntaxError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _host_search_clauses(query) -> tuple[list[str], list]:
    """SQL clauses for parsed ``q`` terms against host alias ``s``/program ``p``.

    Shared by the hosts list and its counts so both always agree. Every term
    ANDs with the others; repeated keys accumulate.
    """
    clauses: list[str] = []
    params: list = []

    for term in query.free_text:
        like = f"%{term}%"
        clauses.append(
            "(s.hostname ILIKE %s OR s.cname ILIKE %s OR p.name ILIKE %s "
            "OR EXISTS (SELECT 1 FROM http_services x "
            "WHERE x.program_id = s.program_id AND x.hostname = s.hostname "
            "AND x.title ILIKE %s))"
        )
        params.extend([like, like, like, like])
    for tech in query.tech:
        clauses.append(
            "EXISTS (SELECT 1 FROM http_services x "
            "WHERE x.program_id = s.program_id AND x.hostname = s.hostname "
            "AND EXISTS (SELECT 1 FROM unnest(x.tech) t WHERE t ILIKE %s))"
        )
        params.append(f"%{tech}%")
    for title in query.titles:
        clauses.append(
            "EXISTS (SELECT 1 FROM http_services x "
            "WHERE x.program_id = s.program_id AND x.hostname = s.hostname "
            "AND x.title ILIKE %s)"
        )
        params.append(f"%{title}%")
    for status in query.statuses:
        clauses.append(
            "EXISTS (SELECT 1 FROM http_services x "
            "WHERE x.program_id = s.program_id AND x.hostname = s.hostname "
            "AND x.status_code = %s)"
        )
        params.append(status)
    for wanted_port in query.ports:
        # port: matches either source (HTTP service port or open port), so
        # users do not need to know which stage found it; the payload keeps
        # both lists separate so the source stays visible in the results.
        clauses.append(
            "(EXISTS (SELECT 1 FROM http_services x "
            "WHERE x.program_id = s.program_id AND x.hostname = s.hostname "
            "AND x.port = %s) "
            "OR EXISTS (SELECT 1 FROM open_ports op "
            "WHERE op.program_id = s.program_id AND op.port = %s "
            "AND op.ip = ANY(s.ips)))"
        )
        params.extend([wanted_port, wanted_port])
    for domain in query.domains:
        clauses.append(
            "(s.hostname = %s OR right(s.hostname, length(%s) + 1) = '.' || %s)"
        )
        params.extend([domain, domain, domain])
    if query.new:
        clause = (
            "EXISTS (SELECT 1 FROM changes c "
            "WHERE c.program_id = s.program_id AND c.hostname = s.hostname "
            "AND c.acknowledged_at IS NULL"
        )
        if query.new_days is not None:
            clause += " AND c.detected_at >= now() - (%s * interval '1 day')"
            params.append(query.new_days)
        clauses.append(clause + ")")
    if query.cdn is True:
        clauses.append(
            "EXISTS (SELECT 1 FROM open_ports op "
            "WHERE op.program_id = s.program_id AND op.ip = ANY(s.ips) "
            "AND op.is_cdn)"
        )
    elif query.cdn is False:
        clauses.append(
            "NOT EXISTS (SELECT 1 FROM open_ports op "
            "WHERE op.program_id = s.program_id AND op.ip = ANY(s.ips) "
            "AND op.is_cdn)"
        )
    return clauses, params


def _data_filters(
    program_id: int | None,
    search: str,
    new_only: bool = False,
    port: int | None = None,
    query=None,
) -> tuple[list[str], list]:
    clauses: list[str] = []
    params: list = []
    if program_id is not None:
        clauses.append("s.program_id = %s")
        params.append(program_id)
    if port is not None:
        clauses.append(
            "EXISTS (SELECT 1 FROM open_ports op "
            "WHERE op.program_id = s.program_id AND op.port = %s "
            "AND op.ip = ANY(s.ips))"
        )
        params.append(port)
    if new_only:
        clauses.append(
            "EXISTS (SELECT 1 FROM changes c "
            "WHERE c.program_id = s.program_id AND c.hostname = s.hostname "
            "AND c.acknowledged_at IS NULL)"
        )
    search = search.strip()
    if search:
        like = f"%{search}%"
        clauses.append(
            "(s.hostname ILIKE %s OR s.cname ILIKE %s OR p.name ILIKE %s)"
        )
        params.extend([like, like, like])
    if query is not None:
        q_clauses, q_params = _host_search_clauses(query)
        clauses.extend(q_clauses)
        params.extend(q_params)
    return clauses, params


def _view_clauses(clauses, params, view, resolved, has_http):
    """Live/pending/resolved/has-http clauses shared by /data and its export."""
    if view == "pending":
        clauses.append(PENDING_SQL)
    elif view == "live":
        clauses.append(LIVE_SQL)
    elif view is None:
        if resolved is not None:
            clauses.append("s.resolved = %s")
            params.append(resolved)
        if has_http is not None:
            clauses.append(HAS_HTTP_SQL if has_http else f"NOT {HAS_HTTP_SQL}")
    return clauses, params


def _program(row: tuple) -> dict:
    return dict(zip(PROGRAM_KEYS, row))


def _job(row: tuple) -> dict:
    return dict(zip(JOB_KEYS, row))


# --- programs -------------------------------------------------------------


PROGRAM_LIST_KEYS = PROGRAM_KEYS + ["hosts_count", "live_count"]


@router.get("/programs", response_model=list[ProgramOut])
def list_programs() -> list[dict]:
    with connection() as conn, conn.cursor() as cur:
        cur.execute(
            f"""
            SELECT {PROGRAM_COLUMNS},
                   (SELECT count(*) FROM subdomains s
                     WHERE s.program_id = programs.id) AS hosts_count,
                   (SELECT count(DISTINCT s.id)
                      FROM subdomains s
                      JOIN http_services h
                        ON h.program_id = s.program_id
                       AND h.hostname = s.hostname
                     WHERE s.program_id = programs.id
                       AND NOT h.stale) AS live_count
            FROM programs
            ORDER BY id
            """
        )
        rows = cur.fetchall()
    return [dict(zip(PROGRAM_LIST_KEYS, row)) for row in rows]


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
            INSERT INTO programs
                (name, scope, ports_authorized, port_profile, tls_enabled)
            VALUES (%s, %s, %s, %s, %s)
            RETURNING {PROGRAM_COLUMNS}
            """,
            (
                name,
                scope,
                payload.ports_authorized,
                payload.port_profile,
                payload.tls_enabled,
            ),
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


@router.put(
    "/programs/{program_id}/settings", response_model=ProgramOut
)
def replace_program_settings(program_id: int, payload: ProgramSettingsIn) -> dict:
    """Ports authorization/profile for a program (ports-specific settings).

    Authorizing also enables the ports stage (and de-authorizing disables
    it): enabled stages have no other editor, and the queue gate needs both
    to be true, so keeping them in sync here avoids a trap where a program
    is authorized but can never queue.
    """
    with connection() as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT enabled_stages, ports_authorized, port_profile, "
            "tls_enabled FROM programs WHERE id = %s",
            (program_id,),
        )
        existing = cur.fetchone()
        if existing is None:
            raise HTTPException(status_code=404, detail="program not found")
        enabled_stages = list(existing[0] or [])
        # Partial update: omitted fields keep their stored values.
        ports_authorized = (
            existing[1] if payload.ports_authorized is None
            else payload.ports_authorized
        )
        port_profile = (
            existing[2] if payload.port_profile is None else payload.port_profile
        )
        tls_enabled = (
            existing[3] if payload.tls_enabled is None else payload.tls_enabled
        )
        if ports_authorized and "ports" not in enabled_stages:
            enabled_stages.append("ports")
        elif not ports_authorized:
            enabled_stages = [s for s in enabled_stages if s != "ports"]

        cur.execute(
            f"""
            UPDATE programs
            SET ports_authorized = %s, port_profile = %s, tls_enabled = %s,
                enabled_stages = %s
            WHERE id = %s
            RETURNING {PROGRAM_COLUMNS}
            """,
            (
                ports_authorized,
                port_profile,
                tls_enabled,
                enabled_stages,
                program_id,
            ),
        )
        row = cur.fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="program not found")
    return _program(row)


# --- jobs -----------------------------------------------------------------

SUPPORTED_STAGES = set(STAGE_ORDER)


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


def _requested_chain(payload: JobIn) -> list[str]:
    """The ordered stages this request runs: the explicit chain, or the
    single legacy stage. Duplicates collapse, order is preserved."""
    if payload.stages is not None:
        return list(dict.fromkeys(payload.stages))
    assert payload.stage is not None  # JobIn validator guarantees one shape
    return [payload.stage]


@router.post("/jobs", status_code=201, response_model=JobOut)
def create_job(payload: JobIn) -> dict:
    try:
        with connection() as conn, conn.cursor() as cur:
            # Read the scope and insert under one transaction so a concurrent
            # scope edit cannot land between the check and the job.
            with conn.transaction():
                cur.execute(
                    "SELECT name, scope, enabled_stages, ports_authorized "
                    "FROM programs WHERE id = %s",
                    (payload.program_id,),
                )
                program = cur.fetchone()
                if program is None:
                    raise HTTPException(status_code=404, detail="program not found")

                program_name, scope, enabled_stages, ports_authorized = program
                chain = _requested_chain(payload)
                stages: list[str] = []
                for stage in chain:
                    stages.extend(_validate_stage(stage, enabled_stages))
                if "ports" in chain and not ports_authorized:
                    raise HTTPException(
                        status_code=400,
                        detail=(
                            "ports stage is not authorized for this program "
                            "(ports_authorized=false); enable it in program "
                            "settings after confirming the program allows "
                            "port scanning"
                        ),
                    )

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

                if len(chain) > 1:
                    # A chained run must not leapfrog work already queued for
                    # this domain: with more than one worker a later stage
                    # could start before the active job finishes. Single-stage
                    # requests keep the per-stage duplicate rule below.
                    cur.execute(
                        """
                        SELECT 1 FROM jobs
                        WHERE program_id = %s AND domain = %s
                          AND status IN ('pending', 'running')
                        LIMIT 1
                        """,
                        (payload.program_id, domain),
                    )
                    if cur.fetchone() is not None:
                        raise HTTPException(
                            status_code=409,
                            detail="This domain already has an active job",
                        )

                cur.execute(
                    f"""
                    INSERT INTO jobs (program_id, domain, stages, remaining_stages)
                    VALUES (%s, %s, %s, %s)
                    RETURNING {JOB_RETURNING}
                    """,
                    (payload.program_id, domain, stages[:1], chain[1:]),
                )
                row = cur.fetchone()

                warning = None
                if chain[0] == "http":
                    cur.execute(
                        """
                        SELECT count(*) FROM subdomains
                        WHERE program_id = %s AND resolved
                          AND last_resolved_at IS NOT NULL
                          AND last_resolved_at >= now() - (%s * interval '1 day')
                          AND (
                              hostname = %s
                              OR right(hostname, length(%s) + 1) = '.' || %s
                          )
                        """,
                        (
                            payload.program_id,
                            HTTP_DNS_RECENCY_DAYS,
                            domain,
                            domain,
                            domain,
                        ),
                    )
                    if cur.fetchone()[0] == 0:
                        warning = (
                            "No recently DNS-resolved hosts in scope; run DNS "
                            "first. This HTTP job will complete with zero results."
                        )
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
    job["warning"] = warning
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
    search: str = Query(
        default="",
        max_length=253,
        description="Only hostnames containing this text (case-insensitive)",
    ),
    limit: int = Query(default=DEFAULT_PAGE_SIZE, ge=1, le=MAX_PAGE_SIZE),
    offset: int = Query(default=0, ge=0),
) -> list[dict]:
    search = search.strip()
    with connection() as conn, conn.cursor() as cur:
        cur.execute("SELECT 1 FROM programs WHERE id = %s", (program_id,))
        if cur.fetchone() is None:
            raise HTTPException(status_code=404, detail="program not found")

        cur.execute(
            SUBDOMAIN_SQL,
            (program_id, program_id, new, search, search, limit, offset),
        )
        rows = cur.fetchall()
    return [dict(zip(SUBDOMAIN_KEYS, row)) for row in rows]


@router.get("/data/counts", response_model=DataCountsOut)
def data_counts(
    program_id: int | None = Query(
        default=None, description="Only hostnames in this program"
    ),
    search: str = Query(
        default="",
        max_length=253,
        description="Hostname, CNAME or program name contains this text",
    ),
    new: bool = Query(
        default=False,
        description="Only hostnames with an unacknowledged change event",
    ),
    port: int | None = Query(
        default=None, ge=1, le=65535,
        description="Only hostnames with this open port on one of their IPs",
    ),
    q: str = Query(
        default="",
        max_length=1000,
        description="Search syntax: tech:, port:, status:, title:, domain:, new:, cdn:",
    ),
) -> dict:
    """Counts for the live/pending/all chips, under the same filters."""
    clauses, params = _data_filters(
        program_id, search, new_only=new, port=port, query=_parse_q(q)
    )
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    with connection() as conn, conn.cursor() as cur:
        cur.execute(
            f"""
            SELECT count(*),
                   count(*) FILTER (WHERE {LIVE_SQL}),
                   count(*) FILTER (WHERE {PENDING_SQL})
            FROM subdomains s
            JOIN programs p ON p.id = s.program_id
            {where}
            """,
            params,
        )
        total, live, pending = cur.fetchone()
    return {"all": total, "live": live, "pending": pending}


@router.get("/data", response_model=list[DataRowOut])
def list_data(
    program_id: int | None = Query(
        default=None, description="Only hostnames in this program"
    ),
    id: int | None = Query(
        default=None, description="Only the hostname with this subdomain id"
    ),
    view: str | None = Query(
        default=None,
        pattern="^(live|pending|all)$",
        description=(
            "Named view: live (a non-stale HTTP service answered), pending "
            "(never DNS-checked) or all. Takes precedence over "
            "resolved/has_http"
        ),
    ),
    resolved: bool | None = Query(
        default=None, description="Filter by the last DNS answer"
    ),
    has_http: bool | None = Query(
        default=None,
        description="Filter hostnames with or without a stored web service",
    ),
    search: str = Query(
        default="",
        max_length=253,
        description="Hostname, CNAME or program name contains this text",
    ),
    new: bool = Query(
        default=False,
        description="Only hostnames with an unacknowledged change event",
    ),
    port: int | None = Query(
        default=None, ge=1, le=65535,
        description="Only hostnames with this open port on one of their IPs",
    ),
    q: str = Query(
        default="",
        max_length=1000,
        description="Search syntax: tech:, port:, status:, title:, domain:, new:, cdn:",
    ),
    limit: int = Query(default=DEFAULT_PAGE_SIZE, ge=1, le=MAX_PAGE_SIZE),
    offset: int = Query(default=0, ge=0),
) -> list[dict]:
    """Flat inventory: one row per hostname across every program."""
    clauses, params = _data_filters(
        program_id, search, new_only=new, port=port, query=_parse_q(q)
    )
    if id is not None:
        clauses.append("s.id = %s")
        params.append(id)
    _view_clauses(clauses, params, view, resolved, has_http)

    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.extend([limit, offset])

    with connection() as conn, conn.cursor() as cur:
        cur.execute(DATA_SQL.format(where=where), params)
        rows = cur.fetchall()
    return [dict(zip(DATA_KEYS, row)) for row in rows]


def _services_clauses(
    *, program_id, view, search, new, port, parsed
) -> tuple[list[str], list]:
    """Filter clauses for services rows (aliases h/s/p), shared by the
    services list and the CSV export so both always agree."""
    clauses: list[str] = []
    params: list = []
    if program_id is not None:
        clauses.append("h.program_id = %s")
        params.append(program_id)
    if view == "live":
        clauses.append("NOT h.stale")
    elif view == "pending":
        clauses.append("s.dns_checked_at IS NULL")
    if search.strip():
        like = f"%{search.strip()}%"
        clauses.append("(h.hostname ILIKE %s OR h.title ILIKE %s OR p.name ILIKE %s)")
        params.extend([like, like, like])
    if new:
        clauses.append(
            "EXISTS (SELECT 1 FROM changes c WHERE c.program_id = h.program_id "
            "AND c.hostname = h.hostname AND c.acknowledged_at IS NULL)"
        )
    if port is not None:
        clauses.append(
            "(h.port = %s OR EXISTS (SELECT 1 FROM open_ports op "
            "WHERE op.program_id = h.program_id AND op.port = %s "
            "AND op.ip = ANY(s.ips)))"
        )
        params.extend([port, port])

    for term in parsed.free_text:
        like = f"%{term}%"
        clauses.append(
            "(h.hostname ILIKE %s OR h.title ILIKE %s OR s.cname ILIKE %s "
            "OR p.name ILIKE %s)"
        )
        params.extend([like, like, like, like])
    for tech in parsed.tech:
        clauses.append(
            "EXISTS (SELECT 1 FROM unnest(h.tech) t WHERE t ILIKE %s)"
        )
        params.append(f"%{tech}%")
    for title in parsed.titles:
        clauses.append("h.title ILIKE %s")
        params.append(f"%{title}%")
    for status in parsed.statuses:
        clauses.append("h.status_code = %s")
        params.append(status)
    for wanted_port in parsed.ports:
        clauses.append(
            "(h.port = %s OR EXISTS (SELECT 1 FROM open_ports op "
            "WHERE op.program_id = h.program_id AND op.port = %s "
            "AND op.ip = ANY(s.ips)))"
        )
        params.extend([wanted_port, wanted_port])
    for domain in parsed.domains:
        clauses.append(
            "(s.hostname = %s OR right(s.hostname, length(%s) + 1) = '.' || %s)"
        )
        params.extend([domain, domain, domain])
    if parsed.new:
        clause = (
            "EXISTS (SELECT 1 FROM changes c "
            "WHERE c.program_id = h.program_id AND c.hostname = h.hostname "
            "AND c.acknowledged_at IS NULL"
        )
        if parsed.new_days is not None:
            clause += " AND c.detected_at >= now() - (%s * interval '1 day')"
            params.append(parsed.new_days)
        clauses.append(clause + ")")
    if parsed.cdn is True:
        clauses.append(
            "EXISTS (SELECT 1 FROM open_ports op "
            "WHERE op.program_id = h.program_id AND op.ip = ANY(s.ips) "
            "AND op.is_cdn)"
        )
    elif parsed.cdn is False:
        clauses.append(
            "NOT EXISTS (SELECT 1 FROM open_ports op "
            "WHERE op.program_id = h.program_id AND op.ip = ANY(s.ips) "
            "AND op.is_cdn)"
        )
    return clauses, params


@router.get("/data/services", response_model=list[DataServiceOut])
def list_data_services(
    program_id: int | None = Query(
        default=None, description="Only services in this program"
    ),
    view: str | None = Query(
        default=None, pattern="^(live|pending|all)$",
        description="live (non-stale service) or pending (host never DNS-checked)",
    ),
    search: str = Query(default="", max_length=253),
    new: bool = Query(default=False),
    port: int | None = Query(
        default=None, ge=1, le=65535,
        description="Service port, or an open port on the host's IPs",
    ),
    q: str = Query(
        default="",
        max_length=1000,
        description="Search syntax: tech:, port:, status:, title:, domain:, new:, cdn:",
    ),
    limit: int = Query(default=DEFAULT_PAGE_SIZE, ge=1, le=MAX_PAGE_SIZE),
    offset: int = Query(default=0, ge=0),
) -> list[dict]:
    """Services view: one row per HTTP service, same ``q`` parser as hosts.

    ``port:`` keeps the hosts semantics — the row's own service port OR an
    open port found on the owning host's IPs — so a search narrows to the
    same hosts in both views.
    """
    parsed = _parse_q(q)
    clauses, params = _services_clauses(
        program_id=program_id, view=view, search=search, new=new, port=port,
        parsed=parsed,
    )
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.extend([limit, offset])
    with connection() as conn, conn.cursor() as cur:
        cur.execute(
            f"""
            SELECT {HTTP_SERVICE_COLUMNS}, h.program_id AS program_id,
                   p.name AS program_name
            FROM http_services h
            JOIN subdomains s
              ON s.program_id = h.program_id AND s.hostname = h.hostname
            JOIN programs p ON p.id = h.program_id
            LEFT JOIN LATERAL (
                SELECT j.id FROM jobs j
                WHERE j.program_id = h.program_id
                  AND 'http' = ANY(j.stages)
                  AND j.status = 'done'
                ORDER BY j.id DESC
                LIMIT 1
            ) latest ON true
            {where}
            ORDER BY h.hostname ASC, h.port ASC
            LIMIT %s OFFSET %s
            """,
            params,
        )
        rows = cur.fetchall()
    return [
        dict(zip(HTTP_SERVICE_KEYS + ["program_id", "program_name"], row))
        for row in rows
    ]


def _csv_safe(value: object) -> str:
    """One CSV cell; leading =,+,-,@ (after whitespace) are quote-prefixed so
    scraped titles/hostnames cannot act as spreadsheet formulas."""
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        value = "; ".join(str(item) for item in value)
    text = str(value)
    if text.lstrip(" \t\r\n")[:1] in ("=", "+", "-", "@"):
        return "'" + text
    return text


def _csv_line(values) -> str:
    buffer = io.StringIO()
    csv.writer(buffer, lineterminator="\n").writerow(
        [_csv_safe(value) for value in values]
    )
    return buffer.getvalue()


@router.get("/data/export.csv")
def export_data_csv(
    request: Request,
    program_id: int | None = Query(default=None),
    view: str | None = Query(default=None, pattern="^(live|pending|all)$"),
    resolved: bool | None = Query(default=None),
    has_http: bool | None = Query(default=None),
    search: str = Query(default="", max_length=253),
    new: bool = Query(default=False),
    port: int | None = Query(default=None, ge=1, le=65535),
    q: str = Query(default="", max_length=1000),
    export_format: str = Query(
        default="hosts", alias="format", pattern="^(hosts|services)$"
    ),
):
    """Streamed CSV export under the current filters (hosts or services).

    The matching row count is checked against EXPORT_MAX_ROWS first, so an
    oversized export fails with a friendly message instead of a truncated
    file. Rows then stream to the client in batches.
    """
    client_key = request.client.host if request.client else "unknown"
    if not rate_limit.allow_export(client_key):
        raise HTTPException(
            status_code=429,
            detail="export rate limit exceeded; try again later",
        )
    parsed = _parse_q(q)

    if export_format == "services":
        clauses, params = _services_clauses(
            program_id=program_id, view=view, search=search, new=new,
            port=port, parsed=parsed,
        )
        count_sql = (
            "SELECT count(*) FROM http_services h "
            "JOIN subdomains s ON s.program_id = h.program_id "
            "AND s.hostname = h.hostname "
            "JOIN programs p ON p.id = h.program_id "
        )
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        header = [
            "hostname", "program_name", "port", "scheme", "status_code",
            "title", "tech", "url", "final_url", "wildcard", "stale",
            "last_checked_at", "tls_subject_dn", "tls_issuer_dn", "tls_sans",
            "tls_not_after", "tls_fingerprint_sha256",
        ]

        def row_values(row):
            return [
                row["hostname"], row["program_name"], row["port"],
                row["scheme"], row["status_code"], row["title"],
                "; ".join(row["tech"] or []), row["url"], row["final_url"],
                row["wildcard"], row["stale"], row["last_checked_at"],
                row["tls_subject_dn"], row["tls_issuer_dn"],
                "; ".join(row["tls_sans"] or []), row["tls_not_after"],
                row["tls_fingerprint_sha256"],
            ]

        keys = HTTP_SERVICE_KEYS + ["program_id", "program_name"]
        data_sql = f"""
            SELECT {HTTP_SERVICE_COLUMNS}, h.program_id AS program_id,
                   p.name AS program_name
            FROM http_services h
            JOIN subdomains s
              ON s.program_id = h.program_id AND s.hostname = h.hostname
            JOIN programs p ON p.id = h.program_id
            LEFT JOIN LATERAL (
                SELECT j.id FROM jobs j
                WHERE j.program_id = h.program_id
                  AND 'http' = ANY(j.stages)
                  AND j.status = 'done'
                ORDER BY j.id DESC
                LIMIT 1
            ) latest ON true
            {where}
            ORDER BY h.hostname ASC, h.port ASC
            LIMIT %s OFFSET %s
        """
    else:
        clauses, params = _data_filters(
            program_id, search, new_only=new, port=port, query=parsed
        )
        _view_clauses(clauses, params, view, resolved, has_http)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        count_sql = (
            "SELECT count(*) FROM subdomains s "
            "JOIN programs p ON p.id = s.program_id "
        )
        header = [
            "hostname", "program_name", "sources", "ips", "cname",
            "resolved", "dns_checked_at", "last_resolved_at", "first_seen",
            "last_seen", "http_services", "open_ports",
        ]

        def row_values(row):
            services = "; ".join(
                f"{svc['port']} {svc['scheme']} {svc['status_code'] or ''} "
                f"{svc['title'] or ''} [{', '.join(svc['tech'] or [])}]".strip()
                for svc in (row["http"] or [])
            )
            open_ports = "; ".join(
                f"{p['ip']}:{p['port']}/{p['protocol']}"
                + (" (cdn)" if p["is_cdn"] else "")
                for p in (row["ports"] or [])
            )
            return [
                row["hostname"], row["program_name"],
                "; ".join(row["sources"] or []),
                "; ".join(row["ips"] or []), row["cname"], row["resolved"],
                row["dns_checked_at"], row["last_resolved_at"],
                row["first_seen"], row["last_seen"], services, open_ports,
            ]

        keys = DATA_KEYS
        data_sql = DATA_SQL.format(where=where)

    with connection() as conn, conn.cursor() as cur:
        cur.execute(count_sql + where, params)
        total = cur.fetchone()[0]
        if total > EXPORT_MAX_ROWS:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Export too large ({total} rows; cap is "
                    f"{EXPORT_MAX_ROWS}). Narrow your filters or apply a "
                    "program filter, then export again."
                ),
            )

    def generate():
        with connection() as conn:
            with conn.cursor() as cur:
                cur.execute(data_sql, [*params, EXPORT_MAX_ROWS, 0])
                yield _csv_line(header)
                while rows := cur.fetchmany(500):
                    for raw_row in rows:
                        yield _csv_line(
                            row_values(dict(zip(keys, raw_row)))
                        )

    return StreamingResponse(
        generate(),
        media_type="text/csv",
        headers={
            "Content-Disposition": (
                f'attachment; filename="surfacex-{export_format}.csv"'
            )
        },
    )


# --- HTTP services --------------------------------------------------------

HTTP_SERVICE_COLUMNS = """
    h.id, h.hostname, h.port, h.scheme, h.url, h.final_url, h.status_code,
    h.title, h.tech, h.headers, h.favicon, h.body_hash, h.content_length,
    h.signature, h.wildcard, h.stale, h.redirects_to_sibling,
    h.last_failure_reason,
    COALESCE(h.first_seen_job_id = latest.id, false) AS is_new,
    COALESCE(h.changed AND h.last_job_id = latest.id, false) AS changed,
    h.first_seen, h.last_seen, h.last_checked_at,
    h.tls_subject_dn, h.tls_issuer_dn, h.tls_sans, h.tls_not_before,
    h.tls_not_after, h.tls_fingerprint_sha256, h.tls_self_signed,
    h.tls_mismatched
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
    "content_length",
    "signature",
    "wildcard",
    "stale",
    "redirects_to_sibling",
    "last_failure_reason",
    "is_new",
    "changed",
    "first_seen",
    "last_seen",
    "last_checked_at",
    "tls_subject_dn",
    "tls_issuer_dn",
    "tls_sans",
    "tls_not_before",
    "tls_not_after",
    "tls_fingerprint_sha256",
    "tls_self_signed",
    "tls_mismatched",
]

# Sortable columns are a whitelist; the value never reaches SQL directly.
HTTP_SORT_COLUMNS = {
    "hostname": "h.hostname",
    "port": "h.port",
    "status": "h.status_code",
    "title": "h.title",
    "tech": "array_to_string(h.tech, ', ')",
    "final_url": "h.final_url",
}


@router.get(
    "/programs/{program_id}/http",
    response_model=list[HttpServiceOut],
)
def list_http_services(
    program_id: int,
    port: int | None = Query(default=None, ge=1, le=65535),
    status_code: int | None = Query(default=None, ge=100, le=599),
    tech: str = Query(default="", max_length=64),
    stale: bool | None = Query(
        default=None,
        description="Filter to live (false) or stale (true) services",
    ),
    wildcard: bool | None = Query(
        default=None,
        description="Filter to services flagged as wildcard/parked",
    ),
    search: str = Query(default="", max_length=253),
    q: str = Query(
        default="",
        max_length=1000,
        description="Search syntax: tech:, port:, status:, title:, domain:, new:, cdn:",
    ),
    sort: str = Query(default="hostname"),
    order: str = Query(default="asc", pattern="^(asc|desc)$"),
    limit: int = Query(default=DEFAULT_PAGE_SIZE, ge=1, le=MAX_PAGE_SIZE),
    offset: int = Query(default=0, ge=0),
) -> list[dict]:
    """Stored web services for a program, with filters and safe sorting."""
    clauses: list[str] = ["h.program_id = %s"]
    params: list = [program_id]
    if port is not None:
        clauses.append("h.port = %s")
        params.append(port)
    if status_code is not None:
        clauses.append("h.status_code = %s")
        params.append(status_code)
    tech = tech.strip()
    if tech:
        clauses.append("EXISTS (SELECT 1 FROM unnest(h.tech) t WHERE t ILIKE %s)")
        params.append(f"%{tech}%")
    if stale is not None:
        clauses.append("h.stale = %s")
        params.append(stale)
    if wildcard is not None:
        clauses.append("h.wildcard = %s")
        params.append(wildcard)
    search = search.strip()
    if search:
        clauses.append("h.hostname ILIKE %s")
        params.append(f"%{search}%")

    # Same q syntax as /data, scoped to this program's services. Host-level
    # terms (domain/new/cdn, port via open ports) resolve through the
    # owning subdomain row.
    parsed = _parse_q(q)
    for term in parsed.free_text:
        like = f"%{term}%"
        clauses.append("(h.hostname ILIKE %s OR h.title ILIKE %s)")
        params.extend([like, like])
    for tech_term in parsed.tech:
        clauses.append("EXISTS (SELECT 1 FROM unnest(h.tech) t WHERE t ILIKE %s)")
        params.append(f"%{tech_term}%")
    for title in parsed.titles:
        clauses.append("h.title ILIKE %s")
        params.append(f"%{title}%")
    for status in parsed.statuses:
        clauses.append("h.status_code = %s")
        params.append(status)
    host_exists = (
        "EXISTS (SELECT 1 FROM subdomains sx "
        "WHERE sx.program_id = h.program_id AND sx.hostname = h.hostname AND %s)"
    )
    for wanted_port in parsed.ports:
        clauses.append(
            "(h.port = %s OR " + host_exists % (
                "EXISTS (SELECT 1 FROM open_ports op "
                "WHERE op.program_id = sx.program_id AND op.port = %s "
                "AND op.ip = ANY(sx.ips))"
            ) + ")"
        )
        params.extend([wanted_port, wanted_port])
    for domain in parsed.domains:
        clauses.append(host_exists % (
            "(sx.hostname = %s OR right(sx.hostname, length(%s) + 1) = '.' || %s)"
        ))
        params.extend([domain, domain, domain])
    if parsed.new:
        clause = (
            "EXISTS (SELECT 1 FROM changes c "
            "WHERE c.program_id = h.program_id AND c.hostname = h.hostname "
            "AND c.acknowledged_at IS NULL"
        )
        if parsed.new_days is not None:
            clause += " AND c.detected_at >= now() - (%s * interval '1 day')"
            params.append(parsed.new_days)
        clauses.append(clause + ")")
    if parsed.cdn is True:
        clauses.append(host_exists % (
            "EXISTS (SELECT 1 FROM open_ports op "
            "WHERE op.program_id = sx.program_id AND op.ip = ANY(sx.ips) "
            "AND op.is_cdn)"
        ))
    elif parsed.cdn is False:
        clauses.append("NOT " + host_exists % (
            "EXISTS (SELECT 1 FROM open_ports op "
            "WHERE op.program_id = sx.program_id AND op.ip = ANY(sx.ips) "
            "AND op.is_cdn)"
        ))

    sort_column = HTTP_SORT_COLUMNS.get(sort, HTTP_SORT_COLUMNS["hostname"])
    direction = "DESC" if order == "desc" else "ASC"
    params.extend([limit, offset])

    with connection() as conn, conn.cursor() as cur:
        cur.execute("SELECT 1 FROM programs WHERE id = %s", (program_id,))
        if cur.fetchone() is None:
            raise HTTPException(status_code=404, detail="program not found")

        cur.execute(
            f"""
            SELECT {HTTP_SERVICE_COLUMNS}
            FROM http_services h
            LEFT JOIN LATERAL (
                SELECT j.id FROM jobs j
                WHERE j.program_id = h.program_id
                  AND 'http' = ANY(j.stages)
                  AND j.status = 'done'
                ORDER BY j.id DESC
                LIMIT 1
            ) latest ON true
            WHERE {' AND '.join(clauses)}
            ORDER BY {sort_column} {direction} NULLS LAST, h.hostname, h.port
            LIMIT %s OFFSET %s
            """,
            params,
        )
        rows = cur.fetchall()
    return [dict(zip(HTTP_SERVICE_KEYS, row)) for row in rows]


@router.get(
    "/programs/{program_id}/http-summary",
    response_model=HttpSummaryOut,
)
def get_http_summary(program_id: int) -> dict:
    """Service totals plus the latest completed HTTP job's counters."""
    with connection() as conn, conn.cursor() as cur:
        cur.execute("SELECT 1 FROM programs WHERE id = %s", (program_id,))
        if cur.fetchone() is None:
            raise HTTPException(status_code=404, detail="program not found")

        cur.execute(
            """
            SELECT count(*),
                   count(*) FILTER (WHERE NOT h.stale),
                   count(*) FILTER (WHERE h.stale),
                   count(*) FILTER (WHERE h.wildcard),
                   count(*) FILTER (
                       WHERE h.first_seen_job_id = latest.id
                   ),
                   count(*) FILTER (
                       WHERE h.changed AND h.last_job_id = latest.id
                   )
            FROM http_services h
            LEFT JOIN LATERAL (
                SELECT j.id FROM jobs j
                WHERE j.program_id = h.program_id
                  AND 'http' = ANY(j.stages)
                  AND j.status = 'done'
                ORDER BY j.id DESC
                LIMIT 1
            ) latest ON true
            WHERE h.program_id = %s
            """,
            (program_id,),
        )
        total, live, stale, wildcard, new, changed = cur.fetchone()

        cur.execute(
            """
            SELECT id, checked, responded, error, finished_at
            FROM jobs
            WHERE program_id = %s AND 'http' = ANY(stages) AND status = 'done'
            ORDER BY id DESC
            LIMIT 1
            """,
            (program_id,),
        )
        last = cur.fetchone()

    return {
        "total": total,
        "live": live,
        "stale": stale,
        "wildcard": wildcard,
        "new": new,
        "changed": changed,
        "last_job_id": last[0] if last else None,
        "last_checked": last[1] if last else None,
        "last_responded": last[2] if last else None,
        "last_error": last[3] if last else None,
        "last_scan_at": last[4] if last else None,
    }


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


# --- changes (Phase 2 change tracking) ---------------------------------------

CHANGE_COLUMNS = """
    id, program_id, domain, hostname, entity_type, entity_id, kind,
    old_value, new_value, job_id, detected_at, acknowledged_at
"""
CHANGE_KEYS = [
    "id",
    "program_id",
    "domain",
    "hostname",
    "entity_type",
    "entity_id",
    "kind",
    "old_value",
    "new_value",
    "job_id",
    "detected_at",
    "acknowledged_at",
]
CHANGE_KINDS = [
    "host_new",
    "host_became_resolved",
    "host_became_unresolved",
    "ips_changed",
    "cname_changed",
    "service_new",
    "service_status_changed",
    "service_title_changed",
    "service_tech_changed",
]


def _require_program(cur, program_id: int) -> None:
    cur.execute("SELECT 1 FROM programs WHERE id = %s", (program_id,))
    if cur.fetchone() is None:
        raise HTTPException(status_code=404, detail="program not found")


def _cleanup_old_changes(cur) -> None:
    """Retention: drop events past CHANGE_EVENT_RETENTION_DAYS (opportunistic)."""
    cur.execute(
        "DELETE FROM changes WHERE detected_at < now() - (%s * interval '1 day')",
        (CHANGE_EVENT_RETENTION_DAYS,),
    )


def _parse_cursor(cursor: str) -> tuple[datetime, int]:
    try:
        detected_raw, id_raw = cursor.rsplit(",", 1)
        return datetime.fromisoformat(detected_raw), int(id_raw)
    except (ValueError, TypeError):
        raise HTTPException(status_code=400, detail="invalid cursor") from None


@router.get("/programs/{program_id}/changes", response_model=ChangeListOut)
def list_changes(
    program_id: int,
    domain: str = Query(default="", max_length=253),
    kind: list[str] = Query(default_factory=list),
    acknowledged: str = Query(default="all", pattern="^(all|true|false)$"),
    since: datetime | None = Query(default=None),
    hostname: str = Query(default="", max_length=253),
    cursor: str | None = Query(default=None),
    limit: int = Query(default=DEFAULT_PAGE_SIZE, ge=1, le=100),
) -> dict:
    """Change events for a program, newest first, cursor paginated."""
    unknown = [k for k in kind if k not in CHANGE_KINDS]
    if unknown:
        raise HTTPException(
            status_code=400, detail=f"unknown change kind(s): {', '.join(unknown)}"
        )
    clauses: list[str] = ["c.program_id = %s"]
    params: list = [program_id]
    if domain.strip():
        clauses.append("c.domain = %s")
        params.append(domain.strip())
    if kind:
        clauses.append("c.kind = ANY(%s)")
        params.append(kind)
    if acknowledged == "true":
        clauses.append("c.acknowledged_at IS NOT NULL")
    elif acknowledged == "false":
        clauses.append("c.acknowledged_at IS NULL")
    if since is not None:
        clauses.append("c.detected_at >= %s")
        params.append(since)
    if hostname.strip():
        clauses.append("c.hostname = %s")
        params.append(hostname.strip().lower())
    if cursor:
        cursor_at, cursor_id = _parse_cursor(cursor)
        clauses.append("(c.detected_at, c.id) < (%s, %s)")
        params.extend([cursor_at, cursor_id])
    params.append(limit + 1)

    with connection() as conn, conn.cursor() as cur:
        _require_program(cur, program_id)
        _cleanup_old_changes(cur)
        cur.execute(
            f"""
            SELECT {CHANGE_COLUMNS}
            FROM changes c
            WHERE {' AND '.join(clauses)}
            ORDER BY c.detected_at DESC, c.id DESC
            LIMIT %s
            """,
            params,
        )
        rows = cur.fetchall()

    items = [dict(zip(CHANGE_KEYS, row)) for row in rows[:limit]]
    next_cursor = None
    if len(rows) > limit:
        last = items[-1]
        next_cursor = f"{last['detected_at'].isoformat()},{last['id']}"
    return {"items": items, "next_cursor": next_cursor}


@router.get(
    "/programs/{program_id}/changes/counts", response_model=ChangeCountsOut
)
def change_counts(program_id: int) -> dict:
    """Unacknowledged events from the last 7 days, grouped by kind."""
    with connection() as conn, conn.cursor() as cur:
        _require_program(cur, program_id)
        _cleanup_old_changes(cur)
        cur.execute(
            """
            SELECT kind, count(*) FROM changes
            WHERE program_id = %s
              AND acknowledged_at IS NULL
              AND detected_at >= now() - interval '7 days'
            GROUP BY kind
            """,
            (program_id,),
        )
        by_kind = {kind: 0 for kind in CHANGE_KINDS}
        for kind, total in cur.fetchall():
            by_kind[kind] = total
    return {"total": sum(by_kind.values()), "by_kind": by_kind}


@router.post(
    "/programs/{program_id}/changes/acknowledge", response_model=ChangeAckOut
)
def acknowledge_changes(program_id: int, payload: ChangeAckIn) -> dict:
    """Acknowledge the given events, or all unacknowledged ones (ids=None)."""
    clauses: list[str] = [
        "program_id = %s",
        "acknowledged_at IS NULL",
    ]
    params: list = [program_id]
    if payload.ids is not None:
        clauses.append("id = ANY(%s)")
        params.append(payload.ids)
    if payload.domain:
        clauses.append("domain = %s")
        params.append(payload.domain)

    with connection() as conn, conn.cursor() as cur:
        _require_program(cur, program_id)
        cur.execute(
            f"UPDATE changes SET acknowledged_at = now() "
            f"WHERE {' AND '.join(clauses)}",
            params,
        )
        acknowledged = cur.rowcount
    return {"acknowledged": acknowledged}
