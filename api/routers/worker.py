"""Worker endpoints: claim jobs, post results, report failures.

Everything here lives under ``/worker/jobs`` and is default-deny: the router
carries ``require_worker`` so a new route cannot forget the token check.

A job runs exactly one stage. Discovery and DNS are separate queue entries.
For a chained run the API queues the next stage from ``remaining_stages``
when this one completes successfully (see ``post_results``); the worker
itself never runs more than the stage it claimed.
"""

import logging
import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Response
from psycopg.types.json import Json

from db import connection
from db.settings import HTTP_DNS_RECENCY_DAYS, PORTS_RECENCY_DAYS
from schemas import FailIn, HeartbeatIn, ResultsIn
from services import stuck_jobs
from services.auth import require_worker
from services.dns import merge_dns_entries
from services.hostnames import clean_source, in_scope, normalize_hostname
from services.http import clean_http_entries
from services.ports import clean_ip_list, clean_port_entries

router = APIRouter(
    prefix="/worker/jobs",
    tags=["worker"],
    dependencies=[Depends(require_worker)],
)

logger = logging.getLogger(__name__)

SUPPORTED_STAGES = {"subdomains", "dns", "ports", "http"}

# Ports that may still be recorded for a CDN/WAF IP: naabu is told to limit
# itself to these, and the API filters again so a worker cannot widen it.
CDN_WEB_PORTS = (80, 443)

# A service missed by this many completed HTTP runs is flagged stale, never
# deleted. Only hosts actually checked by a completed run count as a miss.
STALE_AFTER_FAILED_CHECKS = 3
# Wildcard/parked pages: a meaningful share of one domain's services sharing
# one composite signature. The fixed count stops tiny domains from flagging.
WILDCARD_MIN_HOSTS = 10
WILDCARD_MIN_SHARE = 0.25


@router.get("/next")
def next_job() -> Any:
    """Requeue lease-expired jobs, then claim one pending job and lease it.

    The claim stamps ``locked_at`` / ``lease_expires_at`` / ``worker_id`` and
    hands the worker its lease id plus a heartbeat interval, so the worker can
    keep the lease alive for as long as the stage legitimately runs.
    """
    lease = stuck_jobs.validated_lease_seconds()
    worker_id = uuid.uuid4().hex
    claim_sql = """
        UPDATE jobs j
        SET status = 'running', started_at = now(), locked_at = now(),
            lease_expires_at = now() + (%s * interval '1 second'),
            worker_id = %s
        FROM programs p
        WHERE j.id = (
            SELECT id FROM jobs
            WHERE status = 'pending'
            ORDER BY id
            FOR UPDATE SKIP LOCKED
            LIMIT 1
        )
        AND p.id = j.program_id
        RETURNING j.id, j.program_id, j.domain, j.stages, p.scope,
                  p.tls_enabled, j.locked_at, j.lease_expires_at, j.worker_id
    """
    with connection() as conn, conn.cursor() as cur:
        with conn.transaction():
            # Recover jobs whose worker died before claiming, so this same poll
            # can pick one up. Both statements share one transaction.
            stuck_jobs.requeue_stuck(conn)
            cur.execute(claim_sql, (lease, worker_id))
            row = cur.fetchone()
    if row is None:
        return Response(status_code=204)
    (
        job_id,
        program_id,
        domain,
        stages,
        scope,
        tls_enabled,
        locked_at,
        lease_expires_at,
        claimed_worker_id,
    ) = row
    return {
        "id": job_id,
        "program_id": program_id,
        "domain": domain,
        "stages": stages,
        "scope": scope,
        "tls_enabled": bool(tls_enabled),
        "worker_id": claimed_worker_id,
        "locked_at": locked_at.isoformat() if locked_at else None,
        "lease_expires_at": lease_expires_at.isoformat() if lease_expires_at else None,
        "lease_seconds": lease,
        "heartbeat_interval_seconds": stuck_jobs.heartbeat_interval_seconds(lease),
    }


@router.post("/{job_id}/heartbeat")
def job_heartbeat(job_id: int, payload: HeartbeatIn) -> dict:
    """Renew a running job's lease. Only the claiming worker may renew it.

    A heartbeat from a different worker id means the job was reclaimed after
    this worker's lease expired, so it gets 409 and must stop renewing (its
    eventual results post will likewise lose to the new owner's). A job that
    is unknown or no longer running gets 404, matching ``/fail``.
    """
    lease = stuck_jobs.validated_lease_seconds()
    with connection() as conn, conn.cursor() as cur:
        with conn.transaction():
            cur.execute(
                "SELECT status, worker_id FROM jobs WHERE id = %s FOR UPDATE",
                (job_id,),
            )
            row = cur.fetchone()
            if row is None:
                raise HTTPException(status_code=404, detail="job not found")
            status, owner = row
            if status != "running":
                raise HTTPException(
                    status_code=404, detail="no running job with that id"
                )
            if owner is not None and owner != payload.worker_id:
                raise HTTPException(
                    status_code=409, detail="job is leased by another worker"
                )
            cur.execute(
                """
                UPDATE jobs
                SET locked_at = now(),
                    lease_expires_at = now() + (%s * interval '1 second'),
                    worker_id = COALESCE(worker_id, %s)
                WHERE id = %s AND status = 'running'
                RETURNING locked_at, lease_expires_at
                """,
                (lease, payload.worker_id, job_id),
            )
            locked_at, lease_expires_at = cur.fetchone()
    return {
        "status": "ok",
        "id": job_id,
        "worker_id": payload.worker_id,
        "locked_at": locked_at.isoformat() if locked_at else None,
        "lease_expires_at": lease_expires_at.isoformat() if lease_expires_at else None,
        "lease_seconds": lease,
        "heartbeat_interval_seconds": stuck_jobs.heartbeat_interval_seconds(lease),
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


@router.get("/{job_id}/ips")
def job_ips(job_id: int) -> dict:
    """Unique eligible IPs for a running ports job, plus the program profile.

    Eligible means: an IP of a resolved, in-scope host of this job's domain
    that has no completed ports check within ``PORTS_RECENCY_DAYS`` at the
    program's current profile. An unauthorized program gets an empty list —
    the worker scans nothing and the ingest gate explains why.
    """
    with connection() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT j.program_id, j.domain, j.status, j.stages,
                   p.ports_authorized, p.port_profile
            FROM jobs j JOIN programs p ON p.id = j.program_id
            WHERE j.id = %s
            """,
            (job_id,),
        )
        row = cur.fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="job not found")
        program_id, domain, status, stages, ports_authorized, profile = row
        if status != "running":
            raise HTTPException(
                status_code=409, detail=f"job is {status!r}, not 'running'"
            )

        requested = set(stages or []) & SUPPORTED_STAGES
        if requested != {"ports"}:
            raise HTTPException(
                status_code=409,
                detail="job does not request the ports stage",
            )

        ips: list[str] = []
        if ports_authorized:
            cur.execute(
                """
                SELECT DISTINCT btrim(host_ip) AS ip
                FROM subdomains s, unnest(s.ips) AS host_ip
                WHERE s.program_id = %s
                  AND s.resolved
                  AND (s.hostname = %s
                       OR right(s.hostname, length(%s) + 1) = '.' || %s)
                  AND NOT EXISTS (
                      SELECT 1 FROM ip_port_checks c
                      WHERE c.program_id = s.program_id
                        AND c.ip = btrim(host_ip)
                        AND c.profile = %s
                        AND c.last_checked_at
                            >= now() - (%s * interval '1 day')
                  )
                ORDER BY ip
                """,
                (program_id, domain, domain, domain, profile,
                 PORTS_RECENCY_DAYS),
            )
            ips = [ip for (ip,) in cur.fetchall() if ip]

    return {
        "id": job_id,
        "domain": domain,
        "ips": ips,
        "profile": profile,
        "ports_authorized": bool(ports_authorized),
    }


def _baseline_exists(cur, *, program_id: int, domain: str, stage: str) -> bool:
    """True when this program+domain+stage already completed a baseline run."""
    cur.execute(
        "SELECT 1 FROM stage_baselines "
        "WHERE program_id = %s AND domain = %s AND stage = %s",
        (program_id, domain, stage),
    )
    return cur.fetchone() is not None


def _mark_baseline(cur, *, program_id: int, domain: str, stage: str) -> None:
    cur.execute(
        "INSERT INTO stage_baselines (program_id, domain, stage) "
        "VALUES (%s, %s, %s) ON CONFLICT (program_id, domain, stage) DO NOTHING",
        (program_id, domain, stage),
    )


def _record_change(
    cur,
    *,
    program_id: int,
    domain: str,
    hostname: str,
    entity_type: str,
    entity_id: int | None,
    kind: str,
    old_value: Any,
    new_value: Any,
    job_id: int,
) -> None:
    """Append one row to the changes log. Caller decides baseline/folding."""
    cur.execute(
        """
        INSERT INTO changes
            (program_id, domain, hostname, entity_type, entity_id, kind,
             old_value, new_value, job_id)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            program_id,
            domain,
            hostname,
            entity_type,
            entity_id,
            kind,
            Json(old_value) if old_value is not None else None,
            Json(new_value) if new_value is not None else None,
            job_id,
        ),
    )


def _store_discovery_results(
    cur,
    *,
    job_id: int,
    program_id: int,
    domain: str,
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
    baselined = _baseline_exists(
        cur, program_id=program_id, domain=domain, stage="subdomains"
    )
    inserted_new = 0
    inserted_hosts: list[tuple[int, str, list[str]]] = []
    sources_by_host = {row["hostname"]: row["sources"] for row in rows}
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
            RETURNING id, hostname, (xmax = 0) AS inserted
            """,
            (program_id, job_id, Json(raw), Json(rows)),
        )
        for host_id, hostname, inserted in cur.fetchall():
            if inserted:
                inserted_hosts.append((host_id, hostname, sources_by_host[hostname]))
        inserted_new = len(inserted_hosts)
    updated = len(rows) - inserted_new

    # Change tracking: a brand-new host is one host_new event; a first
    # (baseline) run for this domain stores silently instead.
    if baselined:
        for host_id, hostname, host_sources in inserted_hosts:
            _record_change(
                cur,
                program_id=program_id,
                domain=domain,
                hostname=hostname,
                entity_type="host",
                entity_id=host_id,
                kind="host_new",
                old_value=None,
                new_value={"hostname": hostname, "sources": host_sources},
                job_id=job_id,
            )

    cur.execute(
        """
        UPDATE jobs
        SET status = 'done', finished_at = now(),
            locked_at = NULL, lease_expires_at = NULL, worker_id = NULL,
            found = %s, new = %s, updated = %s, dropped = %s
        WHERE id = %s
        """,
        (found, inserted_new, updated, dropped, job_id),
    )
    if not baselined:
        _mark_baseline(
            cur, program_id=program_id, domain=domain, stage="subdomains"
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

    Only an explicit NXDOMAIN (``dns_status="nxdomain"``) may flip a host to
    unresolved; it keeps its previous ips/cname/last_resolved_at. An
    inconclusive lookup (``dns_status="error"`` — timeout, SERVFAIL, absent
    from dnsx output, or an older worker) only moves ``dns_checked_at`` and
    keeps the stored resolved flag and answer untouched. A dnsx failure sends
    no entries at all, so no host is moved or checked.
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

    baselined = _baseline_exists(
        cur, program_id=program_id, domain=domain, stage="dns"
    )
    inserted_hosts: set[str] = set()
    if scoped:
        # DNS normally only resolves hosts discovery already stored. Inserting
        # an unknown in-scope hostname here is still idempotent and keeps the
        # API safe if a host appears between the fetch and the result post.
        # RETURNING tells us which hosts this ingest created (folding: they
        # emit no DNS child events from this same job).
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
            RETURNING hostname
            """,
            (program_id, job_id, Json(rows)),
        )
        inserted_hosts = {hostname for (hostname,) in cur.fetchall()}

    # hostname -> (id, resolved, ips, cname) as stored before this ingest.
    existing: dict[str, tuple[int, bool, list[str], str | None]] = {}
    if scoped:
        cur.execute(
            """
            SELECT hostname, id, resolved, ips, cname
            FROM subdomains
            WHERE program_id = %s AND hostname = ANY(%s)
            FOR UPDATE
            """,
            (program_id, list(scoped)),
        )
        existing = {
            hostname: (host_id, was_resolved, ips or [], old_cname)
            for hostname, host_id, was_resolved, ips, old_cname in cur.fetchall()
        }

    updates: list[dict] = []
    newly_resolved = 0
    no_longer_resolving = 0
    # (hostname, kind, old_value, new_value) change events for this ingest.
    dns_events: list[tuple[str, str, Any, Any]] = []
    for host, entry in scoped.items():
        row = existing.get(host)
        if row is None:
            continue
        host_id, was_resolved, old_ips, old_cname = row
        status = entry.dns_status or "error"
        if status == "resolved":
            target_resolved = True
            keep_answer = True
            if not was_resolved:
                newly_resolved += 1
        elif status == "nxdomain":
            target_resolved = False
            keep_answer = False
            if was_resolved:
                no_longer_resolving += 1
        else:  # inconclusive: keep stored state, only dns_checked_at moves
            target_resolved = was_resolved
            keep_answer = False

        if baselined and host not in inserted_hosts and status != "error":
            new_ips_sorted = sorted(entry.ips or [])
            if status == "resolved" and not was_resolved:
                # Becoming resolved folds the IP/cname change into this one
                # event instead of also emitting ips/cname children.
                dns_events.append(
                    (
                        host,
                        "host_became_resolved",
                        {"resolved": False},
                        {
                            "resolved": True,
                            "ips": new_ips_sorted,
                            "cname": entry.cname,
                        },
                    )
                )
            elif status == "resolved":
                if sorted(old_ips or []) != new_ips_sorted:
                    dns_events.append(
                        (
                            host,
                            "ips_changed",
                            {"ips": sorted(old_ips or [])},
                            {"ips": new_ips_sorted},
                        )
                    )
                if old_cname != entry.cname:
                    dns_events.append(
                        (
                            host,
                            "cname_changed",
                            {"cname": old_cname},
                            {"cname": entry.cname},
                        )
                    )
            elif status == "nxdomain" and was_resolved:
                dns_events.append(
                    (
                        host,
                        "host_became_unresolved",
                        {"resolved": True, "ips": sorted(old_ips or [])},
                        {"resolved": False},
                    )
                )

        updates.append(
            {
                "hostname": host,
                "resolved": target_resolved,
                "keep_answer": keep_answer,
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
                ips = CASE WHEN r.keep_answer THEN r.ips ELSE s.ips END,
                cname = CASE WHEN r.keep_answer THEN r.cname ELSE s.cname END,
                last_resolved_at = CASE
                    WHEN r.keep_answer AND r.resolved THEN now()
                    ELSE s.last_resolved_at
                END
            FROM jsonb_to_recordset(%s::jsonb)
                AS r(hostname text, resolved boolean, keep_answer boolean,
                     ips text[], cname text)
            WHERE s.program_id = %s AND s.hostname = r.hostname
            """,
            (Json(updates), program_id),
        )

    for hostname, kind, old_value, new_value in dns_events:
        _record_change(
            cur,
            program_id=program_id,
            domain=domain,
            hostname=hostname,
            entity_type="host",
            entity_id=existing[hostname][0],
            kind=kind,
            old_value=old_value,
            new_value=new_value,
            job_id=job_id,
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
            locked_at = NULL, lease_expires_at = NULL, worker_id = NULL,
            newly_resolved = %s, no_longer_resolving = %s, error = %s
        WHERE id = %s
        """,
        (newly_resolved, no_longer_resolving, error, job_id),
    )
    # A failed dnsx run, or one that checked nobody, learned nothing — it
    # must not consume the quiet baseline run for this domain.
    if not baselined and error is None and existing:
        _mark_baseline(cur, program_id=program_id, domain=domain, stage="dns")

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

    cur.execute(
        "SELECT tls_enabled FROM programs WHERE id = %s", (program_id,)
    )
    _tls_row = cur.fetchone()
    tls_active = bool(_tls_row[0]) if _tls_row else True

    # Change tracking state. Events/debounce only apply to a completed run
    # after this domain's baseline; an incomplete (cancelled/timed-out) run
    # stores positive evidence but must not advance debounce or emit events.
    baselined = _baseline_exists(
        cur, program_id=program_id, domain=domain, stage="http"
    )
    track_changes = baselined and completed

    # Existing rows keyed by (hostname, port):
    # (id, status_code, title, tech, pending_title, pending_tech,
    #  tls_subject_dn, tls_issuer_dn, tls_sans, tls_not_before, tls_not_after,
    #  tls_fingerprint_sha256, tls_self_signed, tls_mismatched)
    existing_http: dict[tuple[str, int], tuple] = {}
    if scoped:
        cur.execute(
            """
            SELECT id, hostname, port, status_code, title, tech,
                   pending_title, pending_tech,
                   tls_subject_dn, tls_issuer_dn, tls_sans,
                   tls_not_before, tls_not_after, tls_fingerprint_sha256,
                   tls_self_signed, tls_mismatched
            FROM http_services
            WHERE program_id = %s AND hostname = ANY(%s)
            FOR UPDATE
            """,
            (program_id, sorted({entry.hostname for entry in scoped.values()})),
        )
        for row in cur.fetchall():
            existing_http[(row[1], row[2])] = (
                row[0],
                row[3],
                row[4],
                row[5] or [],
                row[6],
                row[7] or [],
                row[8],
                row[9],
                row[10] or [],
                row[11],
                row[12],
                row[13],
                bool(row[14]),
                bool(row[15]),
            )

    # (key, hostname, kind, old_value, new_value); entity ids resolved after
    # the upsert so brand-new services can reference their new row id.
    http_events: list[tuple[tuple[str, int], str, str, Any, Any]] = []
    rows = []
    for entry in scoped.values():
        key = (entry.hostname, entry.port)
        old = existing_http.get(key)
        eff_title, eff_tech = entry.title, entry.tech
        pending_title: str | None = None
        pending_tech: list[str] = []

        if old is not None and baselined and not completed:
            # Inconclusive run: keep confirmed values and debounce state.
            eff_title = old[2]
            eff_tech = old[3]
            pending_title = old[4]
            pending_tech = old[5]
        elif track_changes and old is not None:
            _id, old_status, old_title, old_tech, old_pending_title, old_pending_tech = old[:6]

            if entry.status_code != old_status:
                http_events.append(
                    (key, entry.hostname, "service_status_changed",
                     {"status_code": old_status}, {"status_code": entry.status_code})
                )

            # Title debounce: a different title only replaces the stored one
            # (and emits) after the same new title is seen twice in a row.
            # A vanished title (None) cannot be pended distinct from "no
            # pending", so it promotes immediately.
            if entry.title != old_title:
                if entry.title is not None and entry.title == old_pending_title:
                    http_events.append(
                        (key, entry.hostname, "service_title_changed",
                         {"title": old_title}, {"title": entry.title})
                    )
                elif entry.title is None:
                    http_events.append(
                        (key, entry.hostname, "service_title_changed",
                         {"title": old_title}, {"title": None})
                    )
                else:
                    eff_title = old_title
                    pending_title = entry.title

            # Tech debounce, compared order-insensitively like titles. An
            # empty candidate list cannot be pended (it equals "no pending"
            # in the column default), so it promotes immediately.
            if sorted(entry.tech) != sorted(old_tech):
                if entry.tech and sorted(entry.tech) == sorted(old_pending_tech):
                    http_events.append(
                        (key, entry.hostname, "service_tech_changed",
                         {"tech": sorted(old_tech)}, {"tech": sorted(entry.tech)})
                    )
                elif not entry.tech:
                    http_events.append(
                        (key, entry.hostname, "service_tech_changed",
                         {"tech": sorted(old_tech)}, {"tech": []})
                    )
                else:
                    eff_tech = old_tech
                    pending_tech = sorted(entry.tech)

            # Certificate change: only a subject/SAN-set change counts. A
            # renewal (new fingerprint/dates, same names) is not an event,
            # and the first cert ever recorded for a service is a fill,
            # not a change (enabling TLS must not flood existing programs).
            if tls_active and entry.tls is not None:
                old_subject, old_sans, old_fingerprint = old[6], old[8] or [], old[11]
                first_fill = (
                    old_fingerprint is None and not old_sans and not old_subject
                )
                if not first_fill and (
                    (entry.tls.subject_dn or None) != (old_subject or None)
                    or sorted(entry.tls.sans) != sorted(old_sans)
                ):
                    http_events.append(
                        (key, entry.hostname, "cert_changed",
                         {"subject_dn": old_subject,
                          "sans": sorted(old_sans),
                          "fingerprint_sha256": old_fingerprint},
                         {"subject_dn": entry.tls.subject_dn,
                          "sans": sorted(entry.tls.sans),
                          "fingerprint_sha256": entry.tls.fingerprint_sha256})
                    )

        # Effective certificate values for the upsert: fresh data only when
        # TLS is active for this program and the run completed; otherwise
        # keep whatever is already stored so a disabled/quiet run or a
        # plain-HTTP answer never clobbers known cert facts with nulls.
        cert_values: tuple | None = None
        if old is not None and (not tls_active or not completed):
            cert_values = old[6:14]
        elif tls_active and entry.tls is not None:
            t = entry.tls
            cert_values = (
                t.subject_dn, t.issuer_dn, list(t.sans),
                t.not_before.isoformat() if t.not_before else None,
                t.not_after.isoformat() if t.not_after else None,
                t.fingerprint_sha256, t.self_signed, t.mismatched,
            )
        elif old is not None:
            cert_values = old[6:14]
        if cert_values is not None:
            (
                cert_subject, cert_issuer, cert_sans, cert_not_before,
                cert_not_after, cert_fingerprint, cert_self_signed,
                cert_mismatched,
            ) = cert_values
            if hasattr(cert_not_before, "isoformat"):
                cert_not_before = cert_not_before.isoformat()
            if hasattr(cert_not_after, "isoformat"):
                cert_not_after = cert_not_after.isoformat()
        else:
            cert_subject = cert_issuer = cert_fingerprint = None
            cert_sans: list[str] = []
            cert_not_before = cert_not_after = None
            cert_self_signed = cert_mismatched = False

        rows.append(
            {
                "hostname": entry.hostname,
                "port": entry.port,
                "scheme": entry.scheme,
                "url": entry.url,
                "final_url": entry.final_url,
                "status_code": entry.status_code,
                "title": eff_title,
                "tech": eff_tech,
                "headers": entry.headers,
                "favicon": entry.favicon,
                "body_hash": entry.body_hash,
                "content_length": entry.content_length,
                "signature": entry.signature,
                "pending_title": pending_title,
                "pending_tech": pending_tech,
                "tls_subject_dn": cert_subject,
                "tls_issuer_dn": cert_issuer,
                "tls_sans": cert_sans,
                "tls_not_before": cert_not_before,
                "tls_not_after": cert_not_after,
                "tls_fingerprint_sha256": cert_fingerprint,
                "tls_self_signed": cert_self_signed,
                "tls_mismatched": cert_mismatched,
            }
        )

    inserted_new = 0
    if rows:
        cur.execute(
            """
            INSERT INTO http_services
                (program_id, hostname, port, scheme, url, final_url,
                 status_code, title, tech, headers, favicon, body_hash,
                 content_length, signature, pending_title, pending_tech,
                 tls_subject_dn, tls_issuer_dn, tls_sans, tls_not_before,
                 tls_not_after, tls_fingerprint_sha256, tls_self_signed,
                 tls_mismatched, first_seen_job_id, last_job_id)
            SELECT %s, r.hostname, r.port, r.scheme, r.url, r.final_url,
                   r.status_code, r.title, r.tech, r.headers::jsonb,
                   r.favicon, r.body_hash, r.content_length, r.signature,
                   r.pending_title, r.pending_tech,
                   r.tls_subject_dn, r.tls_issuer_dn, r.tls_sans,
                   r.tls_not_before, r.tls_not_after,
                   r.tls_fingerprint_sha256, r.tls_self_signed,
                   r.tls_mismatched,
                   %s, %s
            FROM jsonb_to_recordset(%s::jsonb) AS r(
                hostname text, port integer, scheme text, url text,
                final_url text, status_code integer, title text,
                tech text[], headers jsonb, favicon text, body_hash text,
                content_length integer, signature text,
                pending_title text, pending_tech text[],
                tls_subject_dn text, tls_issuer_dn text, tls_sans text[],
                tls_not_before timestamptz, tls_not_after timestamptz,
                tls_fingerprint_sha256 text, tls_self_signed boolean,
                tls_mismatched boolean)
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
                pending_title = EXCLUDED.pending_title,
                pending_tech = EXCLUDED.pending_tech,
                tls_subject_dn = EXCLUDED.tls_subject_dn,
                tls_issuer_dn = EXCLUDED.tls_issuer_dn,
                tls_sans = EXCLUDED.tls_sans,
                tls_not_before = EXCLUDED.tls_not_before,
                tls_not_after = EXCLUDED.tls_not_after,
                tls_fingerprint_sha256 = EXCLUDED.tls_fingerprint_sha256,
                tls_self_signed = EXCLUDED.tls_self_signed,
                tls_mismatched = EXCLUDED.tls_mismatched,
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
            RETURNING id, hostname, port, (xmax = 0) AS inserted
            """,
            (program_id, job_id, job_id, Json(rows)),
        )
        returned = cur.fetchall()
        inserted_new = sum(1 for (_id, _h, _p, inserted) in returned if inserted)
        if track_changes:
            ids_by_key = {(h, p): i for (i, h, p, _ins) in returned}
            inserted_keys = {
                (h, p) for (_i, h, p, inserted) in returned if inserted
            }
            for key in inserted_keys:
                svc_id = ids_by_key[key]
                entry = scoped[key]
                http_events.append(
                    (key, entry.hostname, "service_new", None,
                     {"port": entry.port, "status_code": entry.status_code,
                      "title": entry.title, "tech": sorted(entry.tech)})
                )
            for key, hostname, kind, old_value, new_value in http_events:
                entity_id = existing_http[key][0] if key in existing_http else ids_by_key.get(key)
                _record_change(
                    cur,
                    program_id=program_id,
                    domain=domain,
                    hostname=hostname,
                    entity_type="service",
                    entity_id=entity_id,
                    kind=kind,
                    old_value=old_value,
                    new_value=new_value,
                    job_id=job_id,
                )

        # SANs from grabbed certificates are free discovery: in-scope names
        # become stored hosts tagged with source "tls" (new ones emit
        # host_new when baselined), out-of-scope names are dropped here.
        if tls_active and completed and scoped:
            san_hosts = sorted(
                {
                    san
                    for entry in scoped.values()
                    if entry.tls is not None
                    for san in entry.tls.sans
                    if in_scope(san, scope) and in_scope(san, [domain])
                }
            )
            if san_hosts:
                san_rows = [
                    {"hostname": hostname, "sources": ["tls"]}
                    for hostname in san_hosts
                ]
                cur.execute(
                    """
                    INSERT INTO subdomains
                        (program_id, hostname, sources, first_seen_job_id)
                    SELECT %s, r.hostname, r.sources, %s
                    FROM jsonb_to_recordset(%s::jsonb)
                        AS r(hostname text, sources text[])
                    ON CONFLICT (program_id, hostname) DO UPDATE SET
                        sources = (
                            SELECT array_agg(DISTINCT s)
                            FROM unnest(subdomains.sources || EXCLUDED.sources) s
                        )
                    RETURNING id, hostname, (xmax = 0) AS inserted
                    """,
                    (program_id, job_id, Json(san_rows)),
                )
                if baselined:
                    for host_id, hostname, inserted in cur.fetchall():
                        if inserted:
                            _record_change(
                                cur,
                                program_id=program_id,
                                domain=domain,
                                hostname=hostname,
                                entity_type="host",
                                entity_id=host_id,
                                kind="host_new",
                                old_value=None,
                                new_value={"hostname": hostname,
                                           "sources": ["tls"]},
                                job_id=job_id,
                            )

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
            locked_at = NULL, lease_expires_at = NULL, worker_id = NULL,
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
    # Only a completed run that actually checked hosts consumes the quiet
    # baseline; a tool failure or "run DNS first" zero-check run does not.
    if not baselined and completed and checked > 0:
        _mark_baseline(cur, program_id=program_id, domain=domain, stage="http")

    return {
        "status": "ok",
        "checked": checked,
        "responded": len(scoped),
        "new": inserted_new,
        "updated": len(scoped) - inserted_new,
        "ignored": ignored,
    }


def _ports_raw(payload: ResultsIn) -> dict:
    raw = payload.raw or {}
    section = raw.get("ports") if isinstance(raw, dict) else None
    return section if isinstance(section, dict) else {}


def _store_ports_results(
    cur,
    *,
    job_id: int,
    program_id: int,
    domain: str,
    scope: list[str],
    payload: ResultsIn,
) -> dict:
    """Store open ports for a running ports job. One row per program+ip+port.

    The API re-derives which IPs are eligible (resolved, in-scope hosts of
    this job's domain) and drops everything else, so a worker cannot widen
    the scan by inventing IPs. CDN IPs only ever store 80/443. A blocked or
    failed run stores nothing and checks nothing; an incomplete run stores
    positive evidence but records no checks and emits no events.
    """
    cur.execute(
        "SELECT ports_authorized, port_profile FROM programs WHERE id = %s",
        (program_id,),
    )
    row = cur.fetchone()
    ports_authorized, profile = (row[0], row[1]) if row else (False, "top100")

    raw_ports = _ports_raw(payload)
    status = raw_ports.get("status")
    blocked = status == "blocked"
    tool_failed = status == "error"
    completed_flag = raw_ports.get("completed")
    if not isinstance(completed_flag, bool):
        completed = status == "ok"
    else:
        completed = completed_flag and status == "ok"

    entries = clean_port_entries(payload.ports)
    invalid = len(payload.ports) - len(entries)

    # Eligible IPs and their hosts, derived from stored state (authoritative):
    # ip -> [(host_id, hostname, first_seen), ...] sorted by hostname.
    cur.execute(
        """
        SELECT s.id, s.hostname, s.first_seen, btrim(ip)
        FROM subdomains s, unnest(s.ips) AS ip
        WHERE s.program_id = %s AND s.resolved
          AND (s.hostname = %s
               OR right(s.hostname, length(%s) + 1) = '.' || %s)
        ORDER BY s.hostname, s.id
        """,
        (program_id, domain, domain, domain),
    )
    eligible: dict[str, list[tuple[int, str, Any]]] = {}
    for host_id, hostname, first_seen, ip in cur.fetchall():
        if in_scope(hostname, scope):
            eligible.setdefault(ip, []).append((host_id, hostname, first_seen))

    scoped = {
        key: entry for key, entry in entries.items() if entry.ip in eligible
    }
    ignored = invalid + (len(entries) - len(scoped))
    if ignored:
        logger.warning(
            "job %s: ignored %d invalid or ineligible port result(s)",
            job_id,
            ignored,
        )

    cdn_ips = {
        entry.ip for entry in scoped.values() if entry.is_cdn
    } | {
        ip for ip in clean_ip_list(raw_ports.get("cdn_ips")) if ip in eligible
    }
    checked_ips = [
        ip for ip in clean_ip_list(raw_ports.get("checked_ips"))
        if ip in eligible
    ]
    if completed and not checked_ips and scoped:
        # A worker that did not report its checked set still proved these
        # IPs were scanned by reporting open ports on them.
        checked_ips = sorted({entry.ip for entry in scoped.values()})

    baselined = _baseline_exists(
        cur, program_id=program_id, domain=domain, stage="ports"
    )
    track_changes = baselined and completed and ports_authorized and not blocked

    # Folding threshold: hosts first seen after the last completed ports run
    # for this domain (or after the baseline marker) fold their port events
    # into their host_new instead of emitting separate port_new events.
    fold_after = None
    if track_changes:
        cur.execute(
            """
            SELECT max(finished_at) FROM jobs
            WHERE program_id = %s AND domain = %s AND status = 'done'
              AND 'ports' = ANY(stages) AND id <> %s
               AND finished_at IS NOT NULL
            """,
            (program_id, domain, job_id),
        )
        fold_after = cur.fetchone()[0]
        if fold_after is None:
            cur.execute(
                "SELECT baseline_completed_at FROM stage_baselines "
                "WHERE program_id = %s AND domain = %s AND stage = 'ports'",
                (program_id, domain),
            )
            marker = cur.fetchone()
            fold_after = marker[0] if marker else None

    error = None
    inserted_new = 0
    responded_ips: set[str] = set()
    cdn_filtered = 0

    if blocked:
        error = str(
            raw_ports.get("error")
            or "Ports stage is disabled on this worker (PORTS_ENABLED=false)"
        )[:2000]
    elif not ports_authorized:
        error = (
            "Ports are not authorized for this program "
            "(ports_authorized=false); enable it in program settings "
            "after confirming the program allows port scanning"
        )
    elif tool_failed:
        error = str(raw_ports.get("error") or "naabu failed")[:2000]
    else:
        rows = []
        for entry in scoped.values():
            if entry.ip in cdn_ips and entry.port not in CDN_WEB_PORTS:
                cdn_filtered += 1
                continue
            responded_ips.add(entry.ip)
            rows.append(
                {
                    "ip": entry.ip,
                    "port": entry.port,
                    "protocol": entry.protocol,
                    "is_cdn": entry.ip in cdn_ips,
                }
            )

        if rows:
            cur.execute(
                """
                INSERT INTO open_ports
                    (program_id, ip, port, protocol, is_cdn,
                     first_seen_job_id, last_job_id)
                SELECT %s, r.ip, r.port, r.protocol, r.is_cdn, %s, %s
                FROM jsonb_to_recordset(%s::jsonb) AS r(
                    ip text, port integer, protocol text, is_cdn boolean)
                ON CONFLICT (program_id, ip, port, protocol) DO UPDATE SET
                    is_cdn = EXCLUDED.is_cdn,
                    last_seen = now(),
                    last_checked_at = now(),
                    last_job_id = EXCLUDED.last_job_id
                RETURNING id, ip, port, protocol, (xmax = 0) AS inserted
                """,
                (program_id, job_id, job_id, Json(rows)),
            )
            returned = cur.fetchall()
            inserted_new = sum(1 for (*_, inserted) in returned if inserted)

            if track_changes:
                for port_id, ip, port, protocol, inserted in returned:
                    if not inserted:
                        continue
                    hosts = eligible.get(ip) or []
                    if (
                        fold_after is not None
                        and hosts
                        and all(
                            first_seen is not None and first_seen > fold_after
                            for (_hid, _host, first_seen) in hosts
                        )
                    ):
                        continue
                    _record_change(
                        cur,
                        program_id=program_id,
                        domain=domain,
                        hostname=hosts[0][1] if hosts else ip,
                        entity_type="port",
                        entity_id=port_id,
                        kind="port_new",
                        old_value=None,
                        new_value={
                            "ip": ip,
                            "port": port,
                            "protocol": protocol,
                        },
                        job_id=job_id,
                    )

        if completed and checked_ips:
            cur.execute(
                """
                INSERT INTO ip_port_checks
                    (program_id, ip, last_checked_at, is_cdn, profile)
                SELECT %s, c.ip, now(), c.ip = ANY(%s::text[]), %s
                FROM jsonb_to_recordset(%s::jsonb) AS c(ip text)
                ON CONFLICT (program_id, ip) DO UPDATE SET
                    last_checked_at = now(),
                    is_cdn = EXCLUDED.is_cdn,
                    profile = EXCLUDED.profile
                """,
                (
                    program_id,
                    sorted(cdn_ips),
                    profile,
                    Json([{"ip": ip} for ip in checked_ips]),
                ),
            )

        if completed and not checked_ips:
            error = (
                "0 IPs to check — no resolved in-scope IPs due for a "
                "ports scan; run DNS first or wait out the recency window"
            )

    found = 0 if (blocked or tool_failed or not ports_authorized) else len(scoped)
    cur.execute(
        """
        UPDATE jobs
        SET status = 'done', finished_at = now(),
            locked_at = NULL, lease_expires_at = NULL, worker_id = NULL,
            found = %s, new = %s, updated = %s, dropped = %s,
            checked = %s, responded = %s, error = %s
        WHERE id = %s
        """,
        (
            found,
            inserted_new,
            max(0, found - inserted_new),
            ignored + cdn_filtered,
            len(checked_ips) if not (blocked or tool_failed) else 0,
            len(responded_ips),
            error,
            job_id,
        ),
    )

    if (
        not baselined
        and completed
        and ports_authorized
        and not blocked
        and checked_ips
    ):
        _mark_baseline(cur, program_id=program_id, domain=domain, stage="ports")

    return {
        "status": "blocked" if blocked else "ok",
        "checked": len(checked_ips) if not (blocked or tool_failed) else 0,
        "responded": len(responded_ips),
        "new": inserted_new,
        "updated": max(0, found - inserted_new),
        "ignored": ignored + cdn_filtered,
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
    if stage in ("dns", "ports", "http") and isinstance(section, dict):
        # A blocked ports job (global kill-switch) is a configuration
        # skip, not a tool failure: status "blocked" != "error", so the
        # chain continues to HTTP while the job row explains the block.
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
                    domain=domain,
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
            elif stage == "ports":
                result = _store_ports_results(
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
            SET status = 'failed', finished_at = now(),
                locked_at = NULL, lease_expires_at = NULL, worker_id = NULL,
                error = %s
            WHERE id = %s AND status = 'running'
            RETURNING id
            """,
            (payload.error[:2000], job_id),
        )
        row = cur.fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="no running job with that id")
    return {"status": "failed", "id": job_id}
