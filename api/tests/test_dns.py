"""DNS summary and per-host DNS state exposed to the dashboard."""

import psycopg


def make_program(db: psycopg.Connection) -> int:
    row = db.execute(
        "INSERT INTO programs (name, scope, enabled_stages) "
        "VALUES (%s, %s, %s) RETURNING id",
        ("DNS Program", ["example.com"], ["subdomains", "dns"]),
    ).fetchone()
    return row[0]


def make_done_dns_job(
    db: psycopg.Connection,
    program_id: int,
    *,
    error: str | None = None,
    newly_resolved: int = 0,
    no_longer_resolving: int = 0,
) -> int:
    row = db.execute(
        "INSERT INTO jobs "
        "(program_id, domain, status, stages, finished_at, "
        " newly_resolved, no_longer_resolving, error) "
        "VALUES (%s, %s, 'done', %s, now(), %s, %s, %s) RETURNING id",
        (
            program_id,
            "example.com",
            ["dns"],
            newly_resolved,
            no_longer_resolving,
            error,
        ),
    ).fetchone()
    return row[0]


def test_dns_summary_counts_and_latest_deltas(admin, db) -> None:
    program_id = make_program(db)
    db.execute(
        "INSERT INTO subdomains "
        "(program_id, hostname, resolved, last_resolved_at, dns_checked_at) "
        "VALUES (%s, %s, true, now(), now()), "
        "       (%s, %s, false, NULL, now()), "
        "       (%s, %s, false, NULL, NULL)",
        (
            program_id,
            "a.example.com",
            program_id,
            "b.example.com",
            program_id,
            "c.example.com",
        ),
    )
    make_done_dns_job(
        db, program_id, newly_resolved=1, no_longer_resolving=2
    )

    response = admin.get(f"/programs/{program_id}/dns-summary")
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 3
    assert body["resolved"] == 1
    assert body["unresolved"] == 1
    assert body["unchecked"] == 1
    assert body["newly_resolved"] == 1
    assert body["no_longer_resolving"] == 2
    assert body["last_scan_at"] is not None
    assert body["last_resolved_at"] is not None
    assert body["last_error"] is None


def test_dns_summary_surfaces_the_last_error_as_a_warning(admin, db) -> None:
    program_id = make_program(db)
    make_done_dns_job(db, program_id, error="dnsx is not installed")

    body = admin.get(f"/programs/{program_id}/dns-summary").json()
    assert body["last_error"] == "dnsx is not installed"


def test_dns_summary_ignores_discovery_jobs(admin, db) -> None:
    program_id = make_program(db)
    db.execute(
        "INSERT INTO jobs (program_id, domain, status, stages, finished_at) "
        "VALUES (%s, %s, 'done', %s, now())",
        (program_id, "example.com", ["subdomains"]),
    )

    body = admin.get(f"/programs/{program_id}/dns-summary").json()
    assert body["last_scan_at"] is None
    assert body["newly_resolved"] is None


def test_dns_summary_unknown_program(admin) -> None:
    response = admin.get("/programs/999999/dns-summary")
    assert response.status_code == 404


def test_merge_dns_entries_status_is_authoritative() -> None:
    from schemas.worker import DnsResultIn
    from services.dns import merge_dns_entries

    merged = merge_dns_entries(
        [
            # Contradictory legacy flag: status wins over resolved=True.
            DnsResultIn(hostname="a.example.com", resolved=True, dns_status="nxdomain"),
            DnsResultIn(hostname="b.example.com", resolved=True, dns_status="error"),
            # No status from an older worker: true -> resolved, false -> error
            # (never an inferred NXDOMAIN).
            DnsResultIn(hostname="c.example.com", resolved=True),
            DnsResultIn(hostname="d.example.com", resolved=False),
        ]
    )

    assert merged["a.example.com"].dns_status == "nxdomain"
    assert merged["a.example.com"].resolved is False
    assert merged["b.example.com"].dns_status == "error"
    assert merged["b.example.com"].resolved is False
    assert merged["c.example.com"].dns_status == "resolved"
    assert merged["c.example.com"].resolved is True
    assert merged["d.example.com"].dns_status == "error"
    assert merged["d.example.com"].resolved is False
