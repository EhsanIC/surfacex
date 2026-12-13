"""Worker endpoints: claim jobs, post results, report failures.

Everything here lives under ``/worker/jobs`` and is default-deny: the router
carries ``require_worker`` so a new route cannot forget the token check.

A job runs exactly one stage. Discovery and DNS are separate queue entries.
For a chained run the API queues the next stage from ``remaining_stages``
when this one completes successfully (see ``post_results``); the worker
itself never runs more than the stage it claimed.
"""

import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Response
from psycopg.types.json import Json

from db import connection
from db.settings import HTTP_DNS_RECENCY_DAYS
from schemas import FailIn, ResultsIn
from services import stuck_jobs
from services.auth import require_worker
from services.dns import merge_dns_entries
from services.hostnames import clean_source, in_scope, normalize_hostname
from services.http import clean_http_entries

router = APIRouter(
    prefix="/worker/jobs",
    tags=["worker"],
    dependencies=[Depends(require_worker)],
)

logger = logging.getLogger(__name__)

SUPPORTED_STAGES = {"subdomains", "dns", "http"}

# A service missed by this many completed HTTP runs is flagged stale, never
# deleted. Only hosts actually checked by a completed run count as a miss.
STALE_AFTER_FAILED_CHECKS = 3
# Wildcard/parked pages: a meaningful share of one domain's services sharing
# one composite signature. The fixed count stops tiny domains from flagging.
WILDCARD_MIN_HOSTS = 10
WILDCARD_MIN_SHARE = 0.25


@router.get("/next")
def next_job() -> Any:
    """Requeue timed-out jobs, then claim one pending job and mark it running."""
    claim_sql = """
        UPDATE jobs j
        SET status = 'running', started_at = now()
        FROM programs p
        WHERE j.id = (
            SELECT id FROM jobs
            WHERE status = 'pending'
            ORDER BY id
            FOR UPDATE SKIP LOCKED
            LIMIT 1
        )
        AND p.id = j.program_id
        RETURNING j.id, j.program_id, j.domain, j.stages, p.scope
    """
    with connection() as conn, conn.cursor() as cur:
        with conn.transaction():
            # Recover jobs whose worker died before claiming, so this same poll
            # can pick one up. Both statements share one transaction.
            stuck_jobs.requeue_stuck(conn)
            cur.execute(claim_sql)
            row = cur.fetchone()
    if row is None:
        return Response(status_code=204)
    job_id, program_id, domain, stages, scope = row
    return {
        "id": job_id,
        "program_id": program_id,
        "domain": domain,
        "stages": stages,
        "scope": scope,
    }


@router.get("/{job_id}/hostnames")
def job_hostnames(job_id: int) -> dict:
    """Hostnames for a running job: every stored name for DNS, resolved for HTTP."""
    with connection() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT j.program_id, j.domain, j.status, j.stages
            FROM jobs j
            WHERE j.id = %s
            """,
            (job_id,),
        )
        row = cur.fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="job not found")
        program_id, domain, status, stages = row
        if status != "running":
            raise HTTPException(
                status_code=409, detail=f"job is {status!r}, not 'running'"
            )

        requested = set(stages or []) & SUPPORTED_STAGES
        if requested == {"dns"}:
            cur.execute(
                "SELECT hostname FROM subdomains WHERE program_id = %s "
                "ORDER BY hostname",
                (program_id,),
            )
        elif requested == {"http"}:
            # Only DNS-resolved names are worth probing: unresolved ones just
            # time out and slow the stage down. A recency window keeps a host
            # that last resolved months ago out of the run.
            cur.execute(
                "SELECT hostname FROM subdomains "
                "WHERE program_id = %s AND resolved "
                "AND last_resolved_at IS NOT NULL "
                "AND last_resolved_at >= now() - (%s * interval '1 day') "
                "ORDER BY hostname",
                (program_id, HTTP_DNS_RECENCY_DAYS),
            )
        else:
            raise HTTPException(
                status_code=409,
                detail="job does not request the dns or http stage",
            )

        hostnames = [
            hostname
            for (hostname,) in cur.fetchall()
            if in_scope(hostname, [domain])
        ]
    return {"id": job_id, "domain": domain, "hostnames": hostnames}


def _store_discovery_results(
    cur,
    *,
    job_id: int,
    program_id: int,
    scope: list[str],
    payload: ResultsIn,
) -> dict:
    """Store discovery results for a running job. Never queues another job."""
    # Clean the payload: normalize hostnames, dedupe, merge sources per host.
    by_host: dict[str, set[str]] = {}
    invalid = 0
    for item in payload.subdomains:
        host = normalize_hostname(item.hostname)
        if host is None:
            invalid += 1
            continue
        sources = {clean_source(source) for source in item.sources} or {"unknown"}
        by_host.setdefault(host, set()).update(sources)
    found = len(by_host)
    if invalid:
        # Invalid hostnames never became candidates, so they are not part of
        # found/dropped; log them so a noisy worker is still visible.
        logger.warning("job %s: ignored %d invalid hostname(s)", job_id, invalid)

    rows = [
        {"hostname": host, "sources": sorted(sources)}
        for host, sources in by_host.items()
        if in_scope(host, scope)
    ]
    # Counts always reconcile: found = new + updated + dropped.
    # "dropped" means out of scope only; invalid inputs are logged and
    # excluded from every counter.
    dropped = found - len(rows)

    raw = dict(payload.raw or {})
    raw["job_id"] = job_id
    inserted_new = 0
    if rows:
        # One round trip for the whole batch. On conflict the stored sources
        # are unioned, never replaced. Discovery keeps bumping last_seen.
        cur.execute(
            """
            INSERT INTO subdomains
                (program_id, hostname, sources, first_seen_job_id, raw)
            SELECT %s, r.hostname, r.sources, %s, %s
            FROM jsonb_to_recordset(%s::jsonb)
                AS r(hostname text, sources text[])
            ON CONFLICT (program_id, hostname) DO UPDATE SET
                sources = (
                    SELECT array_agg(DISTINCT s)
                    FROM unnest(subdomains.sources || EXCLUDED.sources) s
                ),
                last_seen = now(),
                raw = EXCLUDED.raw
            RETURNING (xmax = 0) AS inserted
            """,
            (program_id, job_id, Json(raw), Json(rows)),
        )
        inserted_new = sum(
            1 for (inserted,) in cur.fetchall() if inserted
        )
    updated = len(rows) - inserted_new

    cur.execute(
        """
        UPDATE jobs
        SET status = 'done', finished_at = now(),
            found = %s, new = %s, updated = %s, dropped = %s
        WHERE id = %s
        """,
        (found, inserted_new, updated, dropped, job_id),
    )

    return {
        "status": "ok",
        "found": found,
        "new": inserted_new,
        "updated": updated,
        "dropped": dropped,
    }


def _store_dns_results(
    cur,
    *,
    job_id: int,
    program_id: int,
    domain: str,
    scope: list[str],
    payload: ResultsIn,
) -> dict:
    """Store DNS answers for a running job without touching discovery state.

    A host that was checked but did not resolve gets ``dns_checked_at`` set and
    keeps its previous ips/cname/last_resolved_at. A dnsx failure sends no
    entries at all, so no host is moved to unresolved.
    """
    invalid = sum(
        1 for item in payload.dns if normalize_hostname(item.hostname) is None
    )
    merged = merge_dns_entries(payload.dns)
    scoped = {
        host: entry
        for host, entry in merged.items()
        if in_scope(host, scope) and in_scope(host, [domain])
    }
    ignored = invalid + (len(merged) - len(scoped))
    if ignored:
        logger.warning(
            "job %s: ignored %d invalid or out-of-scope DNS hostname(s)",
            job_id,
            ignored,
        )

    if scoped:
        # DNS normally only resolves hosts discovery already stored. Inserting
        # an unknown in-scope hostname here is still idempotent and keeps the
        # API safe if a host appears between the fetch and the result post.
        rows = [
            {"hostname": hostname, "sources": ["dns"]}
            for hostname in scoped
        ]
        cur.execute(
            """
            INSERT INTO subdomains
                (program_id, hostname, sources, first_seen_job_id)
            SELECT %s, r.hostname, r.sources, %s
            FROM jsonb_to_recordset(%s::jsonb)
                AS r(hostname text, sources text[])
            ON CONFLICT (program_id, hostname) DO NOTHING
            """,
            (program_id, job_id, Json(rows)),
        )

    existing: dict[str, bool] = {}
    if scoped:
        cur.execute(
            """
            SELECT hostname, resolved
            FROM subdomains
            WHERE program_id = %s AND hostname = ANY(%s)
            FOR UPDATE
            """,
            (program_id, list(scoped)),
        )
        existing = dict(cur.fetchall())

    updates: list[dict] = []
    newly_resolved = 0
    no_longer_resolving = 0
    for host, entry in scoped.items():
        was_resolved = existing.get(host)
        if was_resolved is None:
            continue
        now_resolved = bool(entry.resolved)
        if now_resolved and not was_resolved:
            newly_resolved += 1
        elif was_resolved and not now_resolved:
            no_longer_resolving += 1
        updates.append(
            {
                "hostname": host,
                "resolved": now_resolved,
                "ips": entry.ips,
                "cname": entry.cname,
            }
        )

    if updates:
        cur.execute(
            """
            UPDATE subdomains s
            SET resolved = r.resolved,
                dns_checked_at = now(),
                ips = CASE WHEN r.resolved THEN r.ips ELSE s.ips END,
                cname = CASE WHEN r.resolved THEN r.cname ELSE s.cname END,
                last_resolved_at = CASE
                    WHEN r.resolved THEN now()
                    ELSE s.last_resolved_at
                END
            FROM jsonb_to_recordset(%s::jsonb)
                AS r(hostname text, resolved boolean,
                     ips text[], cname text)
            WHERE s.program_id = %s AND s.hostname = r.hostname
            """,
            (Json(updates), program_id),
        )

    raw = payload.raw or {}
    dns_raw = raw.get("dns") if isinstance(raw, dict) else None
    error = None
    if isinstance(dns_raw, dict) and dns_raw.get("status") == "error":
        error = str(dns_raw.get("error") or "dnsx failed")[:2000]

    cur.execute(
        """
        UPDATE jobs
        SET status = 'done', finished_at = now(),
            newly_resolved = %s, no_longer_resolving = %s, error = %s
        WHERE id = %s
        """,
        (newly_resolved, no_longer_resolving, error, job_id),
    )

    return {
        "status": "ok",
        "checked": len(existing),
        "newly_resolved": newly_resolved,
        "no_longer_resolving": no_longer_resolving,
        "ignored": ignored,
    }


def _http_raw(payload: ResultsIn) -> dict:
    raw = payload.raw or {}
    http_raw = raw.get("http") if isinstance(raw, dict) else None
    return http_raw if isinstance(http_raw, dict) else {}


def _checked_hostnames(raw_http: dict, domain: str, scope: list[str]) -> list[str]:
    """The hosts a completed run actually probed, cleaned like the results."""
    values = raw_http.get("checked_hostnames")
    if not isinstance(values, list):
        return []
    cleaned: list[str] = []
    seen: set[str] = set()
    for value in values:
        hostname = normalize_hostname(value)
        if hostname is None or hostname in seen:
            continue
        if not in_scope(hostname, scope) or not in_scope(hostname, [domain]):
            continue
        seen.add(hostname)
        cleaned.append(hostname)
    return cleaned


def _probed_ports(raw_http: dict) -> list[int]:
    """Ports the run actually probed; unset means failures cannot be counted."""
    values = raw_http.get("ports")
    if not isinstance(values, list):
        return []
    ports = sorted(
        {
            value
            for value in values
            if isinstance(value, int) and not isinstance(value, bool)
            and 1 <= value <= 65535
        }
    )
    return ports


def _recompute_wildcards(cur, *, program_id: int, domain: str) -> None:
    """Flag services whose composite signature covers a share of the domain."""
    domain_filter = "hostname = %s OR right(hostname, length(%s) + 1) = '.' || %s"
    filter_params = (domain, domain, domain)
    cur.execute(
        f"""
        SELECT signature, count(*) AS matched,
               (
                   SELECT count(*) FROM http_services
                   WHERE program_id = %s AND signature IS NOT NULL
                     AND ({domain_filter})
               ) AS total
        FROM http_services
        WHERE program_id = %s AND signature IS NOT NULL
          AND ({domain_filter})
        GROUP BY signature
        """,
        (program_id, *filter_params, program_id, *filter_params),
    )
    qualifying = [
        signature
        for signature, matched, total in cur.fetchall()
        if total > 0
        and matched >= WILDCARD_MIN_HOSTS
        and matched / total >= WILDCARD_MIN_SHARE
    ]

    cur.execute(
        f"""
        UPDATE http_services
        SET wildcard = COALESCE(signature = ANY(%s::text[]), false)
        WHERE program_id = %s AND ({domain_filter})
        """,
        (qualifying, program_id, *filter_params),
    )


def _recompute_siblings(cur, *, program_id: int, domain: str) -> None:
    """Flag a port-80 row that redirects to the same host's other port."""
    cur.execute(
        """
        UPDATE http_services s
        SET redirects_to_sibling = (
            s.port = 80
            AND s.final_url IS NOT NULL
            AND EXISTS (
                SELECT 1 FROM http_services t
                WHERE t.program_id = s.program_id
                  AND t.hostname = s.hostname
                  AND t.port <> s.port
                  AND t.url = s.final_url
            )
        )
        WHERE s.program_id = %s
          AND (
              s.hostname = %s
              OR right(s.hostname, length(%s) + 1) = '.' || %s
          )
        """,
        (program_id, domain, domain, domain),
    )


def _store_http_results(
    cur,
    *,
    job_id: int,
    program_id: int,
    domain: str,
    scope: list[str],
    payload: ResultsIn,
) -> dict:
    """Store reachable services for a running HTTP job.

    One row per host+port. Unanswered hosts are counted, not stored. A tool
    failure sends no entries and leaves service state untouched, mirroring how
    a dnsx failure never marks hosts unresolved. Services missed by a
    successful run accrue failed checks and go stale; nothing is deleted.
    """
    entries = clean_http_entries(payload.http)
    scoped = {
        key: entry
        for key, entry in entries.items()
        if in_scope(entry.hostname, scope) and in_scope(entry.hostname, [domain])
    }
    ignored = len(entries) - len(scoped)
    if ignored:
        logger.warning(
            "job %s: ignored %d invalid or out-of-scope HTTP service(s)",
            job_id,
            ignored,
        )

    raw_http = _http_raw(payload)
    tool_failed = raw_http.get("status") == "error"
    completed = raw_http.get("completed")
    if not isinstance(completed, bool):
        # Older workers never send the flag; a clean status still counts.
        completed = not tool_failed

    checked_value = raw_http.get("checked")
    if isinstance(checked_value, int) and not isinstance(checked_value, bool) and checked_value >= 0:
        checked = checked_value
    else:
        checked = len(scoped)

    checked_hosts = _checked_hostnames(raw_http, domain, scope)
    probed_ports = _probed_ports(raw_http)

    rows = [
        {
            "hostname": entry.hostname,
            "port": entry.port,
            "scheme": entry.scheme,
            "url": entry.url,
            "final_url": entry.final_url,
            "status_code": entry.status_code,
            "title": entry.title,
            "tech": entry.tech,
            "headers": entry.headers,
            "favicon": entry.favicon,
            "body_hash": entry.body_hash,
            "content_length": entry.content_length,
            "signature": entry.signature,
        }
        for entry in scoped.values()
    ]

    inserted_new = 0
    if rows:
        cur.execute(
            """
            INSERT INTO http_services
                (program_id, hostname, port, scheme, url, final_url,
                 status_code, title, tech, headers, favicon, body_hash,
                 content_length, signature, first_seen_job_id, last_job_id)
            SELECT %s, r.hostname, r.port, r.scheme, r.url, r.final_url,
                   r.status_code, r.title, r.tech, r.headers::jsonb,
                   r.favicon, r.body_hash, r.content_length, r.signature,
                   %s, %s
            FROM jsonb_to_recordset(%s::jsonb) AS r(
                hostname text, port integer, scheme text, url text,
                final_url text, status_code integer, title text,
                tech text[], headers jsonb, favicon text, body_hash text,
                content_length integer, signature text)
            ON CONFLICT (program_id, hostname, port) DO UPDATE SET
                scheme = EXCLUDED.scheme,
                url = EXCLUDED.url,
                final_url = EXCLUDED.final_url,
                previous_status_code = CASE
                    WHEN http_services.status_code IS DISTINCT FROM
                         EXCLUDED.status_code
                    THEN http_services.status_code
                    ELSE http_services.previous_status_code END,
                previous_title = CASE
                    WHEN http_services.title IS DISTINCT FROM EXCLUDED.title
                    THEN http_services.title
                    ELSE http_services.previous_title END,
                previous_favicon = CASE
                    WHEN http_services.favicon IS DISTINCT FROM EXCLUDED.favicon
                    THEN http_services.favicon
                    ELSE http_services.previous_favicon END,
                previous_body_hash = CASE
                    WHEN http_services.body_hash IS DISTINCT FROM
                         EXCLUDED.body_hash
                    THEN http_services.body_hash
                    ELSE http_services.previous_body_hash END,
                status_code = EXCLUDED.status_code,
                title = EXCLUDED.title,
                tech = EXCLUDED.tech,
                headers = EXCLUDED.headers,
                favicon = EXCLUDED.favicon,
                body_hash = EXCLUDED.body_hash,
                content_length = EXCLUDED.content_length,
                signature = EXCLUDED.signature,
                changed = (
                    http_services.status_code IS DISTINCT FROM
                        EXCLUDED.status_code
                    OR http_services.title IS DISTINCT FROM EXCLUDED.title
                    OR http_services.favicon IS DISTINCT FROM EXCLUDED.favicon
                    OR http_services.body_hash IS DISTINCT FROM
                        EXCLUDED.body_hash
                ),
                last_seen = now(),
                last_checked_at = now(),
                last_failure_reason = NULL,
                last_job_id = EXCLUDED.last_job_id,
                failed_checks = 0,
                stale = false
            RETURNING (xmax = 0) AS inserted
            """,
            (program_id, job_id, job_id, Json(rows)),
        )
        inserted_new = sum(1 for (inserted,) in cur.fetchall() if inserted)

    if completed and checked_hosts and probed_ports:
        # Only a host the run actually probed, on a port the run actually
        # tried, can miss. A cancelled, timed-out or DNS-empty run sends no
        # checked set and therefore ages nothing.
        pairs = [
            {"hostname": entry.hostname, "port": entry.port}
            for entry in scoped.values()
        ]
        cur.execute(
            """
            UPDATE http_services s
            SET failed_checks = s.failed_checks + 1,
                stale = (s.failed_checks + 1) >= %s,
                last_failure_reason = 'no_response',
                last_checked_at = now()
            WHERE s.program_id = %s
              AND s.hostname = ANY(%s::text[])
              AND s.port = ANY(%s::integer[])
              AND NOT EXISTS (
                  SELECT 1
                  FROM jsonb_to_recordset(%s::jsonb)
                      AS r(hostname text, port integer)
                  WHERE r.hostname = s.hostname AND r.port = s.port
              )
            """,
            (
                STALE_AFTER_FAILED_CHECKS,
                program_id,
                checked_hosts,
                probed_ports,
                Json(pairs),
            ),
        )

    if completed:
        # Self-healing on every completed run: a page that stops looking like
        # the parked cluster becomes a normal service again.
        _recompute_wildcards(cur, program_id=program_id, domain=domain)
        _recompute_siblings(cur, program_id=program_id, domain=domain)

    error = None
    if tool_failed:
        error = str(raw_http.get("error") or "httpx failed")[:2000]
    elif completed and checked == 0:
        # A clear message beats a silent empty job: this is usually HTTP
        # queued before DNS ever ran.
        error = "0 hosts to check — no resolved hosts in scope; run DNS first"

    cur.execute(
        """
        UPDATE jobs
        SET status = 'done', finished_at = now(),
            found = %s, new = %s, updated = %s, dropped = %s,
            checked = %s, responded = %s, error = %s
        WHERE id = %s
        """,
        (
            len(scoped),
            inserted_new,
            len(scoped) - inserted_new,
            ignored,
            checked,
            len(scoped),
            error,
            job_id,
        ),
    )

    return {
        "status": "ok",
        "checked": checked,
        "responded": len(scoped),
        "new": inserted_new,
        "updated": len(scoped) - inserted_new,
        "ignored": ignored,
    }


def _should_chain(stage: str, payload: ResultsIn) -> bool:
    """Whether a completed job may queue its next chained stage.

    Tool failures complete as ``done`` with an error (only ``/fail`` marks a
    job ``failed``), so "done" alone is not success: a dnsx/httpx failure
    stops the chain. A stage that simply had nothing eligible to check (the
    HTTP ``checked == 0`` case) completes cleanly and the chain continues.
    """
    raw = payload.raw or {}
    section = raw.get(stage) if isinstance(raw, dict) else None
    if stage in ("dns", "http") and isinstance(section, dict):
        return section.get("status") != "error"
    return True


def _enqueue_next(cur, *, program_id: int, domain: str, remaining: list[str]) -> None:
    """Queue the next chained stage unless one is already active for it.

    Runs inside the completing job's transaction, after its status update.
    The ``WHERE NOT EXISTS`` guard plus the partial unique index on
    (program_id, domain, stages) keep a manually queued copy of the next
    stage from being duplicated.
    """
    next_stage = remaining[0]
    cur.execute(
        """
        INSERT INTO jobs (program_id, domain, stages, remaining_stages)
        SELECT %s, %s, %s, %s
        WHERE NOT EXISTS (
            SELECT 1 FROM jobs
            WHERE program_id = %s AND domain = %s
              AND status IN ('pending', 'running')
              AND stages = %s
        )
        """,
        (
            program_id,
            domain,
            [next_stage],
            remaining[1:],
            program_id,
            domain,
            [next_stage],
        ),
    )


@router.post("/{job_id}/results")
def post_results(job_id: int, payload: ResultsIn) -> dict:
    """Store results for the one stage this running job requested."""
    with connection() as conn, conn.cursor() as cur:
        with conn.transaction():
            cur.execute(
                """
                SELECT j.program_id, j.domain, j.status, j.stages,
                       j.remaining_stages, p.scope
                FROM jobs j JOIN programs p ON p.id = j.program_id
                WHERE j.id = %s
                FOR UPDATE OF j
                """,
                (job_id,),
            )
            row = cur.fetchone()
            if row is None:
                raise HTTPException(status_code=404, detail="job not found")
            program_id, domain, status, stages, remaining_stages, scope = row
            if status != "running":
                raise HTTPException(
                    status_code=409, detail=f"job is {status!r}, not 'running'"
                )

            requested = set(stages or []) & SUPPORTED_STAGES
            if len(requested) != 1:
                detail = (
                    "job requests more than one stage"
                    if requested
                    else "job does not request a supported stage"
                )
                raise HTTPException(status_code=409, detail=detail)
            stage = requested.pop()

            if stage == "subdomains":
                result = _store_discovery_results(
                    cur,
                    job_id=job_id,
                    program_id=program_id,
                    scope=scope,
                    payload=payload,
                )
            elif stage == "dns":
                result = _store_dns_results(
                    cur,
                    job_id=job_id,
                    program_id=program_id,
                    domain=domain,
                    scope=scope,
                    payload=payload,
                )
            else:
                result = _store_http_results(
                    cur,
                    job_id=job_id,
                    program_id=program_id,
                    domain=domain,
                    scope=scope,
                    payload=payload,
                )

            # Chained run: queue the next stage in this same transaction, only
            # when this job genuinely succeeded (see _should_chain). Failed
            # jobs never reach here — /fail simply does not enqueue.
            if remaining_stages and _should_chain(stage, payload):
                _enqueue_next(
                    cur,
                    program_id=program_id,
                    domain=domain,
                    remaining=list(remaining_stages),
                )
            return result


@router.post("/{job_id}/fail")
def fail_job(job_id: int, payload: FailIn) -> dict:
    """Mark a running job as failed. Finished jobs cannot be overwritten."""
    with connection() as conn, conn.cursor() as cur:
        cur.execute(
            """
            UPDATE jobs
            SET status = 'failed', finished_at = now(), error = %s
            WHERE id = %s AND status = 'running'
            RETURNING id
            """,
            (payload.error[:2000], job_id),
        )
        row = cur.fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="no running job with that id")
    return {"status": "failed", "id": job_id}
