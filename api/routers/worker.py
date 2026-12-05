"""Worker endpoints: claim jobs, post results, report failures.

Everything here lives under ``/worker/jobs`` and is default-deny: the router
carries ``require_worker`` so a new route cannot forget the token check.
"""

import logging
from typing import Any

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Response
from psycopg.types.json import Json

from db import database_url
from schemas import FailIn, ResultsIn
from services import stuck_jobs
from services.auth import require_worker
from services.hostnames import clean_source, in_scope, normalize_hostname

router = APIRouter(
    prefix="/worker/jobs",
    tags=["worker"],
    dependencies=[Depends(require_worker)],
)

logger = logging.getLogger(__name__)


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
    with psycopg.connect(database_url()) as conn, conn.cursor() as cur:
        # Recover jobs whose worker died before claiming, so this same poll can
        # pick one up. Both statements share one transaction.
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


@router.post("/{job_id}/results")
def post_results(job_id: int, payload: ResultsIn) -> dict:
    """Store results for a running job: validate, scope-check, upsert, mark done."""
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

    with psycopg.connect(database_url()) as conn, conn.cursor() as cur:
        with conn.transaction():
            cur.execute(
                """
                SELECT j.program_id, j.status, p.scope
                FROM jobs j JOIN programs p ON p.id = j.program_id
                WHERE j.id = %s
                FOR UPDATE OF j
                """,
                (job_id,),
            )
            row = cur.fetchone()
            if row is None:
                raise HTTPException(status_code=404, detail="job not found")
            program_id, status, scope = row
            if status != "running":
                raise HTTPException(
                    status_code=409, detail=f"job is {status!r}, not 'running'"
                )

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
                # One round trip for the whole batch. On conflict the stored
                # sources are unioned, never replaced.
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


@router.post("/{job_id}/fail")
def fail_job(job_id: int, payload: FailIn) -> dict:
    """Mark a running job as failed. Finished jobs cannot be overwritten."""
    with psycopg.connect(database_url()) as conn, conn.cursor() as cur:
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
