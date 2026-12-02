"""SurfaceX API: worker authentication, job queue, and result storage.

The worker talks only to these endpoints, over a token header, and never
touches the database itself. The API is the authority: it validates, checks
scope, deduplicates, and stores.

Run:
    uvicorn main:app --reload
"""

from typing import Any

import psycopg
from fastapi import FastAPI, HTTPException, Response
from pydantic import BaseModel, Field
from psycopg.types.json import Json

from db import database_url
from helpers import clean_source, in_scope, normalize_hostname
from middleware import worker_auth_middleware

app = FastAPI(title="SurfaceX API", version="0.1.0")
app.middleware("http")(worker_auth_middleware)



# ------------------------------------------------------------ endpoints ----


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/jobs/next")
def next_job() -> Any:
    """Claim one pending job (FOR UPDATE SKIP LOCKED) and mark it running."""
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


class SubdomainIn(BaseModel):
    hostname: str
    source: str = "unknown"


class ResultsIn(BaseModel):
    stages_ran: list[str] = Field(default_factory=list)
    subdomains: list[SubdomainIn] = Field(default_factory=list)
    raw: dict[str, Any] | None = None


@app.post("/jobs/{job_id}/results")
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
        by_host.setdefault(host, set()).add(clean_source(item.source))
    found = len(by_host)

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

            out_of_scope = 0
            inserted_new = 0
            for host, sources in by_host.items():
                if not in_scope(host, scope):
                    out_of_scope += 1
                    continue
                raw = dict(payload.raw or {})
                raw["job_id"] = job_id
                cur.execute(
                    """
                    INSERT INTO subdomains (program_id, hostname, sources, raw)
                    VALUES (%s, %s, %s, %s)
                    ON CONFLICT (program_id, hostname) DO UPDATE SET
                        sources = (
                            SELECT array_agg(DISTINCT s)
                            FROM unnest(subdomains.sources || EXCLUDED.sources) s
                        ),
                        last_seen = now(),
                        raw = EXCLUDED.raw
                    RETURNING (xmax = 0) AS inserted
                    """,
                    (program_id, host, sorted(sources), Json(raw)),
                )
                if cur.fetchone()[0]:
                    inserted_new += 1
            dropped = invalid + out_of_scope
            updated = found - out_of_scope - inserted_new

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


class FailIn(BaseModel):
    error: str = "unknown error"


@app.post("/jobs/{job_id}/fail")
def fail_job(job_id: int, payload: FailIn) -> dict:
    """Mark a running (or stuck pending) job as failed and store the error."""
    with psycopg.connect(database_url()) as conn, conn.cursor() as cur:
        cur.execute(
            """
            UPDATE jobs
            SET status = 'failed', finished_at = now(), error = %s
            WHERE id = %s AND status IN ('pending', 'running')
            RETURNING id
            """,
            (payload.error[:2000], job_id),
        )
        row = cur.fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="no pending/running job with that id")
    return {"status": "failed", "id": job_id}
