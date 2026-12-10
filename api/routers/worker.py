"""Worker endpoints: claim jobs, post results, report failures.

Everything here lives under ``/worker/jobs`` and is default-deny: the router
carries ``require_worker`` so a new route cannot forget the token check.

A job runs exactly one stage. Discovery and DNS are separate queue entries;
this module never creates a follow-up job.
"""

import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Response
from psycopg.types.json import Json

from db import connection
from schemas import FailIn, ResultsIn
from services import stuck_jobs
from services.auth import require_worker
from services.dns import merge_dns_entries
from services.hostnames import clean_source, in_scope, normalize_hostname

router = APIRouter(
    prefix="/worker/jobs",
    tags=["worker"],
    dependencies=[Depends(require_worker)],
)

logger = logging.getLogger(__name__)

SUPPORTED_STAGES = {"subdomains", "dns"}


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
    """All stored hostnames for a running DNS job's domain, root included."""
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
        if "dns" not in stages:
            raise HTTPException(
                status_code=409, detail="job does not request the dns stage"
            )

        cur.execute(
            "SELECT hostname FROM subdomains WHERE program_id = %s ORDER BY hostname",
            (program_id,),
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


@router.post("/{job_id}/results")
def post_results(job_id: int, payload: ResultsIn) -> dict:
    """Store results for the one stage this running job requested."""
    with connection() as conn, conn.cursor() as cur:
        with conn.transaction():
            cur.execute(
                """
                SELECT j.program_id, j.domain, j.status, j.stages, p.scope
                FROM jobs j JOIN programs p ON p.id = j.program_id
                WHERE j.id = %s
                FOR UPDATE OF j
                """,
                (job_id,),
            )
            row = cur.fetchone()
            if row is None:
                raise HTTPException(status_code=404, detail="job not found")
            program_id, domain, status, stages, scope = row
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
                return _store_discovery_results(
                    cur,
                    job_id=job_id,
                    program_id=program_id,
                    scope=scope,
                    payload=payload,
                )
            return _store_dns_results(
                cur,
                job_id=job_id,
                program_id=program_id,
                domain=domain,
                scope=scope,
                payload=payload,
            )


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
