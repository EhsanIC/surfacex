"""Seed mockup data so every dashboard view has something realistic to show.

Creates two programs named "... (Mock)" with hostnames covering every state
the UI renders: DNS resolved / unresolved / not checked, ips, CNAMEs,
multiple discovery sources, and HTTP services on 80/443 (redirects, error
statuses, stale and wildcard pages, tech, headers, titles). Finished
subdomains/dns/http jobs are seeded too, so the job list and the DNS/HTTP
summaries are populated.

Idempotent: programs are reused by name, hostnames and services upsert on
their unique keys, and jobs are only seeded once per program/domain/stage.
Remove everything with:

    DELETE FROM programs WHERE name LIKE '%(Mock)';

Usage (from api/, after `python db/migrate.py`):
    python db/seed_mock.py
"""

import hashlib
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import psycopg
from psycopg.types.json import Jsonb

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from db.settings import database_url

NOW = datetime.now(timezone.utc)


def hours_ago(hours: float) -> datetime:
    return NOW - timedelta(hours=hours)


def fake_hash(label: str) -> str:
    return hashlib.sha256(label.encode()).hexdigest()[:32]


# Each host: sources, DNS state, and HTTP services (httpx-style fields).
# dns_checked_hours_ago=None means DNS never asked (the "Not checked" badge).
MOCK_PROGRAMS = [
    {
        "name": "Acme Bug Bounty (Mock)",
        "scope": ["acme.example"],
        "domain": "acme.example",
        "hosts": [
            {
                "hostname": "www.acme.example",
                "sources": ["crtsh", "subfinder", "wayback"],
                "ips": ["192.0.2.10", "198.51.100.23"],
                "cname": "edge.acme-cdn.example",
                "resolved": True,
                "dns_checked_hours_ago": 5,
                "last_resolved_hours_ago": 5,
                "first_seen_days_ago": 21,
                "services": [
                    {
                        "port": 80,
                        "scheme": "http",
                        "status_code": 301,
                        "final_url": "https://www.acme.example/",
                        "title": "Acme",
                        "tech": ["nginx"],
                        "redirects_to_sibling": True,
                    },
                    {
                        "port": 443,
                        "scheme": "https",
                        "status_code": 200,
                        "title": "Acme — Home",
                        "tech": ["nginx", "Next.js", "Cloudflare"],
                        "headers": {
                            "server": "nginx",
                            "content-type": "text/html; charset=utf-8",
                            "strict-transport-security": "max-age=31536000",
                        },
                        "content_length": 15234,
                        "changed": True,
                        "previous_title": "Acme",
                    },
                ],
            },
            {
                "hostname": "api.acme.example",
                "sources": ["crtsh", "hackertarget"],
                "ips": ["192.0.2.11"],
                "cname": None,
                "resolved": True,
                "dns_checked_hours_ago": 5,
                "last_resolved_hours_ago": 5,
                "first_seen_days_ago": 18,
                "services": [
                    {
                        "port": 443,
                        "scheme": "https",
                        "status_code": 200,
                        "title": "Acme API",
                        "tech": ["Express", "Node.js"],
                        "headers": {"content-type": "application/json"},
                        "content_length": 128,
                    },
                ],
            },
            {
                "hostname": "admin.acme.example",
                "sources": ["subfinder", "anubis"],
                "ips": ["192.0.2.12"],
                "cname": None,
                "resolved": True,
                "dns_checked_hours_ago": 26,
                "last_resolved_hours_ago": 26,
                "first_seen_days_ago": 12,
                "services": [
                    {
                        "port": 443,
                        "scheme": "https",
                        "status_code": 302,
                        "final_url": "https://admin.acme.example/login",
                        "title": "Sign in",
                        "tech": ["Django", "Python"],
                        "headers": {"server": "gunicorn"},
                        "content_length": 2048,
                    },
                ],
            },
            {
                "hostname": "shop.acme.example",
                "sources": ["wayback", "certspotter"],
                "ips": ["198.51.100.44"],
                "cname": None,
                "resolved": True,
                "dns_checked_hours_ago": 5,
                "last_resolved_hours_ago": 5,
                "first_seen_days_ago": 9,
                "services": [
                    {
                        "port": 443,
                        "scheme": "https",
                        "status_code": 500,
                        "title": "Internal Server Error",
                        "tech": ["Apache", "PHP"],
                        "content_length": 512,
                    },
                ],
            },
            {
                "hostname": "mail.acme.example",
                "sources": ["crtsh"],
                "ips": ["192.0.2.25"],
                "cname": None,
                "resolved": True,
                "dns_checked_hours_ago": 50,
                "last_resolved_hours_ago": 50,
                "first_seen_days_ago": 30,
                "services": [],
            },
            {
                "hostname": "parked.acme.example",
                "sources": ["anubis"],
                "ips": ["198.51.100.99"],
                "cname": None,
                "resolved": True,
                "dns_checked_hours_ago": 5,
                "last_resolved_hours_ago": 5,
                "first_seen_days_ago": 7,
                "services": [
                    {
                        "port": 443,
                        "scheme": "https",
                        "status_code": 200,
                        "title": "Parked Domain",
                        "tech": [],
                        "wildcard": True,
                        "content_length": 890,
                    },
                ],
            },
            {
                "hostname": "old.acme.example",
                "sources": ["wayback"],
                "ips": [],
                "cname": None,
                "resolved": False,
                "dns_checked_hours_ago": 5,
                "last_resolved_hours_ago": None,
                "first_seen_days_ago": 40,
                "services": [],
            },
            {
                "hostname": "staging.acme.example",
                "sources": ["subfinder", "crtsh"],
                "ips": [],
                "cname": None,
                "resolved": False,
                "dns_checked_hours_ago": None,
                "last_resolved_hours_ago": None,
                "first_seen_days_ago": 2,
                "services": [],
            },
        ],
    },
    {
        "name": "Globex Security (Mock)",
        "scope": ["globex.example"],
        "domain": "globex.example",
        "hosts": [
            {
                "hostname": "www.globex.example",
                "sources": ["crtsh", "subfinder"],
                "ips": ["203.0.113.7"],
                "cname": "cdn.globex-cdn.example",
                "resolved": True,
                "dns_checked_hours_ago": 3,
                "last_resolved_hours_ago": 3,
                "first_seen_days_ago": 14,
                "services": [
                    {
                        "port": 80,
                        "scheme": "http",
                        "status_code": 301,
                        "final_url": "https://www.globex.example/",
                        "title": "Globex",
                        "tech": ["nginx"],
                        "redirects_to_sibling": True,
                    },
                    {
                        "port": 443,
                        "scheme": "https",
                        "status_code": 200,
                        "title": "Globex Corporation",
                        "tech": ["nginx", "jQuery", "Bootstrap"],
                        "headers": {"server": "nginx"},
                        "content_length": 9876,
                    },
                ],
            },
            {
                "hostname": "status.globex.example",
                "sources": ["hackertarget"],
                "ips": ["203.0.113.8"],
                "cname": None,
                "resolved": True,
                "dns_checked_hours_ago": 3,
                "last_resolved_hours_ago": 3,
                "first_seen_days_ago": 11,
                "services": [
                    {
                        "port": 443,
                        "scheme": "https",
                        "status_code": 404,
                        "title": "Not Found",
                        "tech": ["nginx"],
                        "content_length": 153,
                    },
                ],
            },
            {
                "hostname": "dev.globex.example",
                "sources": ["subfinder", "wayback"],
                "ips": ["203.0.113.20"],
                "cname": None,
                "resolved": True,
                "dns_checked_hours_ago": 72,
                "last_resolved_hours_ago": 72,
                "first_seen_days_ago": 25,
                "services": [
                    {
                        "port": 443,
                        "scheme": "https",
                        "status_code": 200,
                        "title": "Globex Dev",
                        "tech": ["Apache"],
                        "stale": True,
                        "failed_checks": 3,
                        "last_failure_reason": "timeout",
                        "content_length": 4321,
                    },
                ],
            },
            {
                "hostname": "vpn.globex.example",
                "sources": ["crtsh"],
                "ips": ["203.0.113.30"],
                "cname": None,
                "resolved": True,
                "dns_checked_hours_ago": 3,
                "last_resolved_hours_ago": 3,
                "first_seen_days_ago": 20,
                "services": [],
            },
            {
                "hostname": "legacy.globex.example",
                "sources": ["wayback", "anubis"],
                "ips": [],
                "cname": None,
                "resolved": False,
                "dns_checked_hours_ago": 3,
                "last_resolved_hours_ago": None,
                "first_seen_days_ago": 33,
                "services": [],
            },
            {
                "hostname": "beta.globex.example",
                "sources": ["certspotter"],
                "ips": [],
                "cname": None,
                "resolved": False,
                "dns_checked_hours_ago": None,
                "last_resolved_hours_ago": None,
                "first_seen_days_ago": 1,
                "services": [],
            },
        ],
    },
]

# Finished jobs per program, so job lists and DNS/HTTP summaries are populated.
MOCK_JOBS = [
    {
        "stage": "subdomains",
        "finished_hours_ago": 6 * 24,
        "found": 42,
        "new": 3,
        "updated": 39,
        "dropped": 1,
    },
    {
        "stage": "dns",
        "finished_hours_ago": 48,
        "checked": 42,
        "newly_resolved": 2,
        "no_longer_resolving": 1,
    },
    {
        "stage": "http",
        "finished_hours_ago": 5,
        "checked": 35,
        "responded": 29,
    },
]


def upsert_program(cur, program: dict) -> int:
    cur.execute("SELECT id FROM programs WHERE name = %s", (program["name"],))
    row = cur.fetchone()
    if row:
        return row[0]
    cur.execute(
        """
        INSERT INTO programs (name, scope, enabled_stages)
        VALUES (%s, %s, %s)
        RETURNING id
        """,
        (
            program["name"],
            program["scope"],
            ["subdomains", "dns", "http"],
        ),
    )
    return cur.fetchone()[0]


def seed_jobs(cur, program_id: int, domain: str) -> dict[str, int]:
    """Insert the finished mock jobs once; return {stage: job_id}."""
    job_ids: dict[str, int] = {}
    for job in MOCK_JOBS:
        cur.execute(
            """
            SELECT id FROM jobs
            WHERE program_id = %s AND domain = %s AND status = 'done'
              AND %s = ANY(stages)
            ORDER BY finished_at DESC
            LIMIT 1
            """,
            (program_id, domain, job["stage"]),
        )
        row = cur.fetchone()
        if row:
            job_ids[job["stage"]] = row[0]
            continue
        finished = hours_ago(job["finished_hours_ago"])
        started = finished - timedelta(minutes=4)
        cur.execute(
            """
            INSERT INTO jobs
                (program_id, domain, stages, status, started_at, finished_at,
                 found, new, updated, dropped,
                 newly_resolved, no_longer_resolving, checked, responded)
            VALUES (%s, %s, %s, 'done', %s, %s,
                    %s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING id
            """,
            (
                program_id,
                domain,
                [job["stage"]],
                started,
                finished,
                job.get("found"),
                job.get("new"),
                job.get("updated"),
                job.get("dropped"),
                job.get("newly_resolved"),
                job.get("no_longer_resolving"),
                job.get("checked"),
                job.get("responded"),
            ),
        )
        job_ids[job["stage"]] = cur.fetchone()[0]
    return job_ids


def upsert_host(cur, program_id: int, job_ids: dict[str, int], host: dict) -> None:
    checked = host["dns_checked_hours_ago"]
    resolved = host["last_resolved_hours_ago"]
    cur.execute(
        """
        INSERT INTO subdomains
            (program_id, hostname, sources, ips, cname, resolved,
             dns_checked_at, last_resolved_at, first_seen, last_seen,
             first_seen_job_id)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (program_id, hostname) DO UPDATE SET
            sources = EXCLUDED.sources,
            ips = EXCLUDED.ips,
            cname = EXCLUDED.cname,
            resolved = EXCLUDED.resolved,
            dns_checked_at = EXCLUDED.dns_checked_at,
            last_resolved_at = EXCLUDED.last_resolved_at,
            first_seen = LEAST(subdomains.first_seen, EXCLUDED.first_seen),
            last_seen = EXCLUDED.last_seen,
            first_seen_job_id = COALESCE(
                subdomains.first_seen_job_id, EXCLUDED.first_seen_job_id)
        """,
        (
            program_id,
            host["hostname"],
            host["sources"],
            host["ips"],
            host["cname"],
            host["resolved"],
            hours_ago(checked) if checked is not None else None,
            hours_ago(resolved) if resolved is not None else None,
            NOW - timedelta(days=host["first_seen_days_ago"]),
            hours_ago(checked or 24),
            job_ids.get("subdomains"),
        ),
    )


def upsert_service(
    cur, program_id: int, job_ids: dict[str, int], hostname: str, service: dict
) -> None:
    scheme = service["scheme"]
    url = f"{scheme}://{hostname}/"
    label = f"{hostname}:{service['port']}"
    cur.execute(
        """
        INSERT INTO http_services
            (program_id, hostname, port, scheme, url, final_url, status_code,
             title, tech, headers, favicon, body_hash, content_length,
             signature, wildcard, stale, failed_checks,
             redirects_to_sibling, last_failure_reason, changed,
             previous_title, first_seen, last_seen, last_checked_at,
             last_job_id, first_seen_job_id)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (program_id, hostname, port) DO UPDATE SET
            scheme = EXCLUDED.scheme,
            url = EXCLUDED.url,
            final_url = EXCLUDED.final_url,
            status_code = EXCLUDED.status_code,
            title = EXCLUDED.title,
            tech = EXCLUDED.tech,
            headers = EXCLUDED.headers,
            favicon = EXCLUDED.favicon,
            body_hash = EXCLUDED.body_hash,
            content_length = EXCLUDED.content_length,
            signature = EXCLUDED.signature,
            wildcard = EXCLUDED.wildcard,
            stale = EXCLUDED.stale,
            failed_checks = EXCLUDED.failed_checks,
            redirects_to_sibling = EXCLUDED.redirects_to_sibling,
            last_failure_reason = EXCLUDED.last_failure_reason,
            changed = EXCLUDED.changed,
            previous_title = EXCLUDED.previous_title,
            last_seen = EXCLUDED.last_seen,
            last_checked_at = EXCLUDED.last_checked_at,
            last_job_id = EXCLUDED.last_job_id
        """,
        (
            program_id,
            hostname,
            service["port"],
            scheme,
            url,
            service.get("final_url") or url,
            service.get("status_code"),
            service.get("title"),
            service.get("tech") or [],
            Jsonb(service.get("headers") or {}),
            fake_hash(f"favicon:{label}"),
            fake_hash(f"body:{label}"),
            service.get("content_length"),
            fake_hash(f"signature:{label}"),
            service.get("wildcard", False),
            service.get("stale", False),
            service.get("failed_checks", 0),
            service.get("redirects_to_sibling", False),
            service.get("last_failure_reason"),
            service.get("changed", False),
            service.get("previous_title"),
            NOW - timedelta(days=14),
            hours_ago(5),
            hours_ago(5),
            job_ids.get("http"),
            job_ids.get("http"),
        ),
    )


def main() -> None:
    with psycopg.connect(database_url()) as conn:
        with conn.cursor() as cur:
            for program in MOCK_PROGRAMS:
                program_id = upsert_program(cur, program)
                job_ids = seed_jobs(cur, program_id, program["domain"])
                for host in program["hosts"]:
                    upsert_host(cur, program_id, job_ids, host)
                    for service in host["services"]:
                        upsert_service(
                            cur, program_id, job_ids, host["hostname"], service
                        )
                print(
                    f"{program['name']}: id={program_id}, "
                    f"{len(program['hosts'])} hosts seeded"
                )

    print("done. Remove with: DELETE FROM programs WHERE name LIKE '%(Mock)';")


if __name__ == "__main__":
    main()
