"""Integration tests for the worker endpoints against the real test database.

Fixtures are inserted with plain SQL (no mocking) so the tests exercise the
actual scope checks, upserts and job-state transitions.
"""

import psycopg


def make_program(
    db: psycopg.Connection,
    scope: tuple[str, ...] = ("example.com",),
    stages: tuple[str, ...] = ("subdomains",),
) -> int:
    """Insert a program and return its id.

    Tests pin ``enabled_stages`` explicitly. A job always carries its own single
    stage; discovery never queues a DNS job.
    """
    row = db.execute(
        "INSERT INTO programs (name, scope, enabled_stages) "
        "VALUES (%s, %s, %s) RETURNING id",
        ("Test Program", list(scope), list(stages)),
    ).fetchone()
    return row[0]


def make_job(
    db: psycopg.Connection,
    program_id: int,
    domain: str = "example.com",
    status: str = "pending",
    stages: tuple[str, ...] = ("subdomains",),
    remaining: tuple[str, ...] = (),
) -> int:
    """Insert a scan job and return its id."""
    row = db.execute(
        "INSERT INTO jobs (program_id, domain, status, stages, remaining_stages) "
        "VALUES (%s, %s, %s, %s, %s) RETURNING id",
        (program_id, domain, status, list(stages), list(remaining)),
    ).fetchone()
    return row[0]


def jobs_for(db: psycopg.Connection, program_id: int) -> list[tuple]:
    return db.execute(
        "SELECT stages, remaining_stages, status FROM jobs "
        "WHERE program_id = %s ORDER BY id",
        (program_id,),
    ).fetchall()


def seed_subdomain(
    db: psycopg.Connection,
    program_id: int,
    hostname: str,
    *,
    ips: tuple[str, ...] = (),
    cname: str | None = None,
    resolved: bool = False,
    last_resolved_at: str | None = None,
    dns_checked_at: str | None = None,
) -> None:
    """Insert a discovered hostname, optionally with an earlier DNS answer."""
    db.execute(
        "INSERT INTO subdomains "
        "(program_id, hostname, sources, ips, cname, resolved, "
        " last_resolved_at, dns_checked_at) "
        "VALUES (%s, %s, %s, %s, %s, %s, "
        "        CASE WHEN %s::text IS NULL THEN NULL ELSE now() - %s::interval END, "
        "        CASE WHEN %s::text IS NULL THEN NULL ELSE now() - %s::interval END)",
        (
            program_id,
            hostname,
            ["crtsh"],
            list(ips),
            cname,
            resolved,
            last_resolved_at,
            last_resolved_at,
            dns_checked_at,
            dns_checked_at,
        ),
    )


def subdomains_for(db: psycopg.Connection, program_id: int) -> list[tuple[str, list[str]]]:
    """(hostname, sources) pairs stored for a program, ordered by hostname."""
    rows = db.execute(
        "SELECT hostname, sources FROM subdomains WHERE program_id = %s ORDER BY hostname",
        (program_id,),
    ).fetchall()
    return [(hostname, sorted(sources)) for hostname, sources in rows]


def test_requests_without_token_are_rejected(client) -> None:
    response = client.get("/worker/jobs/next")
    assert response.status_code == 401
    assert response.json() == {"detail": "invalid worker token"}


def test_requests_with_wrong_token_are_rejected(client) -> None:
    response = client.get("/worker/jobs/next", headers={"x-worker-token": "nope"})
    assert response.status_code == 401


def test_next_job_returns_204_when_no_pending_job(client, auth, db) -> None:
    response = client.get("/worker/jobs/next", headers=auth)
    assert response.status_code == 204
    assert response.content == b""


def test_next_job_claims_pending_job_once(client, auth, db) -> None:
    program_id = make_program(db)
    job_id = make_job(db, program_id)

    response = client.get("/worker/jobs/next", headers=auth)
    assert response.status_code == 200
    body = response.json()
    assert body["id"] == job_id
    assert body["program_id"] == program_id
    assert body["domain"] == "example.com"
    assert body["stages"] == ["subdomains"]
    assert body["scope"] == ["example.com"]

    status, started_at = db.execute(
        "SELECT status, started_at FROM jobs WHERE id = %s", (job_id,)
    ).fetchone()
    assert status == "running"
    assert started_at is not None

    # The job is no longer pending, so a second poll finds nothing.
    assert client.get("/worker/jobs/next", headers=auth).status_code == 204


def test_results_mixed_payload(client, auth, db) -> None:
    program_id = make_program(db, scope=("example.com",))
    job_id = make_job(db, program_id, status="running")

    payload = {
        "stages_ran": ["subdomains"],
        "subdomains": [
            {"hostname": "WWW.Example.com", "sources": ["subfinder"]},
            {"hostname": "www.example.com.", "sources": ["crtsh"]},
            {"hostname": "*.api.example.com", "sources": ["SubFinder"]},
            {"hostname": "evil.com", "sources": ["crtsh"]},
            {"hostname": "notexample.com", "sources": ["crtsh"]},
            {"hostname": "not a hostname", "sources": ["crtsh"]},
        ],
        "raw": {"tool": "subfinder"},
    }

    response = client.post(f"/worker/jobs/{job_id}/results", headers=auth, json=payload)
    assert response.status_code == 200
    body = response.json()
    assert body == {
        "status": "ok",
        "found": 4,  # distinct valid hosts, including the two out of scope
        "new": 2,
        "updated": 0,
        "dropped": 2,  # out of scope only; the invalid hostname is ignored
    }
    assert body["found"] == body["new"] + body["updated"] + body["dropped"]

    # Only the in-scope hosts are stored, with sources merged per host.
    assert subdomains_for(db, program_id) == [
        ("api.example.com", ["subfinder"]),
        ("www.example.com", ["crtsh", "subfinder"]),
    ]

    row = db.execute(
        """
        SELECT status, found, new, updated, dropped, finished_at
        FROM jobs WHERE id = %s
        """,
        (job_id,),
    ).fetchone()
    status, found, new, updated, dropped, finished_at = row
    assert status == "done"
    assert (found, new, updated, dropped) == (4, 2, 0, 2)
    assert finished_at is not None

    raw = db.execute(
        "SELECT raw FROM subdomains WHERE program_id = %s AND hostname = %s",
        (program_id, "www.example.com"),
    ).fetchone()[0]
    assert raw["tool"] == "subfinder"
    assert raw["job_id"] == job_id

    provenance = db.execute(
        "SELECT DISTINCT first_seen_job_id FROM subdomains WHERE program_id = %s",
        (program_id,),
    ).fetchall()
    assert provenance == [(job_id,)]


def test_results_rejects_job_that_is_still_pending(client, auth, db) -> None:
    program_id = make_program(db)
    job_id = make_job(db, program_id, status="pending")

    response = client.post(
        f"/worker/jobs/{job_id}/results",
        headers=auth,
        json={"subdomains": [{"hostname": "www.example.com", "sources": ["subfinder"]}]},
    )
    assert response.status_code == 409
    assert "pending" in response.json()["detail"]
    assert subdomains_for(db, program_id) == []


def test_results_unknown_job_returns_404(client, auth, db) -> None:
    response = client.post(
        "/worker/jobs/999999/results",
        headers=auth,
        json={"subdomains": [{"hostname": "www.example.com", "sources": ["subfinder"]}]},
    )
    assert response.status_code == 404
    assert response.json() == {"detail": "job not found"}


def test_second_scan_reports_only_updates(client, auth, db) -> None:
    program_id = make_program(db)
    hosts = [
        {"hostname": "www.example.com", "sources": ["subfinder"]},
        {"hostname": "api.example.com", "sources": ["subfinder"]},
    ]

    first_job = make_job(db, program_id, status="running")
    first = client.post(
        f"/worker/jobs/{first_job}/results", headers=auth, json={"subdomains": hosts}
    )
    assert first.status_code == 200
    assert first.json()["new"] == 2

    before = db.execute(
        "SELECT first_seen, last_seen FROM subdomains "
        "WHERE program_id = %s AND hostname = %s",
        (program_id, "www.example.com"),
    ).fetchone()

    second_job = make_job(db, program_id, status="running")
    second = client.post(
        f"/worker/jobs/{second_job}/results",
        headers=auth,
        json={
            "subdomains": [
                {"hostname": "www.example.com", "sources": ["crtsh"]},
                {"hostname": "API.example.com.", "sources": ["subfinder"]},
            ]
        },
    )
    assert second.status_code == 200
    second_body = second.json()
    assert second_body == {
        "status": "ok",
        "found": 2,
        "new": 0,
        "updated": 2,
        "dropped": 0,
    }
    assert (
        second_body["found"]
        == second_body["new"] + second_body["updated"] + second_body["dropped"]
    )

    assert subdomains_for(db, program_id) == [
        ("api.example.com", ["subfinder"]),
        ("www.example.com", ["crtsh", "subfinder"]),
    ]

    after = db.execute(
        "SELECT first_seen, last_seen FROM subdomains "
        "WHERE program_id = %s AND hostname = %s",
        (program_id, "www.example.com"),
    ).fetchone()
    assert after[0] == before[0]  # first_seen is preserved
    assert after[1] >= before[1]  # last_seen moves forward

    provenance = db.execute(
        "SELECT first_seen_job_id FROM subdomains "
        "WHERE program_id = %s AND hostname = %s",
        (program_id, "www.example.com"),
    ).fetchone()[0]
    assert provenance == first_job  # the later scan does not take ownership


def test_multiple_sources_are_kept(client, auth, db) -> None:
    program_id = make_program(db)
    job_id = make_job(db, program_id, status="running")

    response = client.post(
        f"/worker/jobs/{job_id}/results",
        headers=auth,
        json={
            "subdomains": [
                {"hostname": "www.example.com", "sources": ["crtsh", "wayback"]}
            ]
        },
    )
    assert response.status_code == 200
    assert response.json()["new"] == 1
    assert subdomains_for(db, program_id) == [
        ("www.example.com", ["crtsh", "wayback"])
    ]


def test_later_scan_unions_sources(client, auth, db) -> None:
    program_id = make_program(db)
    host = {"hostname": "www.example.com"}

    first_job = make_job(db, program_id, status="running")
    first = client.post(
        f"/worker/jobs/{first_job}/results",
        headers=auth,
        json={"subdomains": [{**host, "sources": ["crtsh"]}]},
    )
    assert first.status_code == 200
    assert first.json()["new"] == 1

    second_job = make_job(db, program_id, status="running")
    second = client.post(
        f"/worker/jobs/{second_job}/results",
        headers=auth,
        json={"subdomains": [{**host, "sources": ["wayback"]}]},
    )
    assert second.status_code == 200
    assert second.json()["new"] == 0
    assert second.json()["updated"] == 1

    # The conflict path unions; it does not replace the earlier source.
    assert subdomains_for(db, program_id) == [
        ("www.example.com", ["crtsh", "wayback"])
    ]


def test_large_batch_is_inserted(client, auth, db) -> None:
    program_id = make_program(db)
    job_id = make_job(db, program_id, status="running")
    hosts = [
        {"hostname": f"host{i}.example.com", "sources": ["crtsh"]}
        for i in range(250)
    ]

    response = client.post(
        f"/worker/jobs/{job_id}/results",
        headers=auth,
        json={"subdomains": hosts},
    )
    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "found": 250,
        "new": 250,
        "updated": 0,
        "dropped": 0,
    }
    stored = db.execute(
        "SELECT count(*) FROM subdomains WHERE program_id = %s", (program_id,)
    ).fetchone()[0]
    assert stored == 250


def test_fail_job_stores_error(client, auth, db) -> None:
    program_id = make_program(db)
    job_id = make_job(db, program_id, status="running")

    response = client.post(
        f"/worker/jobs/{job_id}/fail", headers=auth, json={"error": "subfinder crashed"}
    )
    assert response.status_code == 200
    assert response.json() == {"status": "failed", "id": job_id}

    status, error, finished_at = db.execute(
        "SELECT status, error, finished_at FROM jobs WHERE id = %s", (job_id,)
    ).fetchone()
    assert status == "failed"
    assert error == "subfinder crashed"
    assert finished_at is not None


def test_fail_unknown_job_returns_404(client, auth, db) -> None:
    response = client.post(
        "/worker/jobs/999999/fail", headers=auth, json={"error": "nope"}
    )
    assert response.status_code == 404


def test_results_rejects_a_done_job(client, auth, db) -> None:
    program_id = make_program(db)
    job_id = make_job(db, program_id, status="done")

    response = client.post(
        f"/worker/jobs/{job_id}/results",
        headers=auth,
        json={"subdomains": [{"hostname": "www.example.com", "sources": ["subfinder"]}]},
    )
    assert response.status_code == 409


def test_fail_rejects_a_done_job(client, auth, db) -> None:
    program_id = make_program(db)
    job_id = make_job(db, program_id, status="done")

    response = client.post(
        f"/worker/jobs/{job_id}/fail", headers=auth, json={"error": "late"}
    )
    assert response.status_code == 404


def test_fail_rejects_a_pending_job(client, auth, db) -> None:
    program_id = make_program(db)
    job_id = make_job(db, program_id, status="pending")

    response = client.post(
        f"/worker/jobs/{job_id}/fail", headers=auth, json={"error": "nope"}
    )
    assert response.status_code == 404


# --- DNS ------------------------------------------------------------------


def test_discovery_never_queues_a_dns_job(client, auth, db) -> None:
    program_id = make_program(db, stages=("subdomains", "dns"))
    job_id = make_job(db, program_id, status="running")

    response = client.post(
        f"/worker/jobs/{job_id}/results",
        headers=auth,
        json={"subdomains": [{"hostname": "www.example.com"}]},
    )

    assert response.status_code == 200
    count = db.execute(
        "SELECT count(*) FROM jobs WHERE program_id = %s", (program_id,)
    ).fetchone()[0]
    assert count == 1


def test_hostnames_returns_stored_hosts_for_the_domain(client, auth, db) -> None:
    program_id = make_program(
        db, scope=("example.com", "other.test"), stages=("subdomains", "dns")
    )
    job_id = make_job(db, program_id, status="running", stages=("dns",))
    for hostname in (
        "example.com",
        "www.example.com",
        "api.example.com",
        "www.other.test",
    ):
        seed_subdomain(db, program_id, hostname)

    response = client.get(f"/worker/jobs/{job_id}/hostnames", headers=auth)

    assert response.status_code == 200
    assert response.json() == {
        "id": job_id,
        "domain": "example.com",
        "hostnames": ["api.example.com", "example.com", "www.example.com"],
    }


def test_hostnames_rejects_a_job_that_is_not_running(client, auth, db) -> None:
    program_id = make_program(db, stages=("subdomains", "dns"))
    job_id = make_job(db, program_id, status="done", stages=("dns",))

    response = client.get(f"/worker/jobs/{job_id}/hostnames", headers=auth)

    assert response.status_code == 409
    assert "done" in response.json()["detail"]


def test_hostnames_rejects_a_discovery_job(client, auth, db) -> None:
    program_id = make_program(db)
    job_id = make_job(db, program_id, status="running")

    response = client.get(f"/worker/jobs/{job_id}/hostnames", headers=auth)

    assert response.status_code == 409
    assert "dns or http" in response.json()["detail"]


def test_hostnames_unknown_job_returns_404(client, auth, db) -> None:
    response = client.get("/worker/jobs/999999/hostnames", headers=auth)

    assert response.status_code == 404
    assert response.json() == {"detail": "job not found"}


def test_hostnames_requires_the_worker_token(client) -> None:
    response = client.get("/worker/jobs/1/hostnames")

    assert response.status_code == 401
    assert response.json() == {"detail": "invalid worker token"}


def test_dns_results_mark_a_host_resolved(client, auth, db) -> None:
    program_id = make_program(db, stages=("subdomains", "dns"))
    job_id = make_job(db, program_id, status="running", stages=("dns",))
    seed_subdomain(db, program_id, "www.example.com")

    response = client.post(
        f"/worker/jobs/{job_id}/results",
        headers=auth,
        json={
            "dns": [
                {
                    "hostname": "WWW.example.com.",
                    "resolved": True,
                    "ips": ["1.2.3.4", "1.2.3.4", "2606:2800:220:1::1"],
                    "cname": "Example.com.",
                }
            ]
        },
    )

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "checked": 1,
        "newly_resolved": 1,
        "no_longer_resolving": 0,
        "ignored": 0,
    }

    row = db.execute(
        "SELECT ips, cname, resolved, last_resolved_at, dns_checked_at "
        "FROM subdomains WHERE program_id = %s AND hostname = %s",
        (program_id, "www.example.com"),
    ).fetchone()
    ips, cname, resolved, last_resolved_at, dns_checked_at = row
    assert ips == ["1.2.3.4", "2606:2800:220:1::1"]
    assert cname == "example.com"
    assert resolved is True
    assert last_resolved_at is not None
    assert dns_checked_at is not None

    status, newly_resolved, no_longer_resolving = db.execute(
        "SELECT status, newly_resolved, no_longer_resolving FROM jobs WHERE id = %s",
        (job_id,),
    ).fetchone()
    assert status == "done"
    assert (newly_resolved, no_longer_resolving) == (1, 0)

    # A DNS-only job must not fill in discovery counters.
    found, new, updated, dropped = db.execute(
        "SELECT found, new, updated, dropped FROM jobs WHERE id = %s",
        (job_id,),
    ).fetchone()
    assert (found, new, updated, dropped) == (None, None, None, None)


def test_resolved_dns_result_does_not_touch_last_seen(client, auth, db) -> None:
    program_id = make_program(db, stages=("subdomains", "dns"))
    job_id = make_job(db, program_id, status="running", stages=("dns",))
    seed_subdomain(db, program_id, "www.example.com")
    last_seen = db.execute(
        "SELECT last_seen FROM subdomains "
        "WHERE program_id = %s AND hostname = %s",
        (program_id, "www.example.com"),
    ).fetchone()[0]

    response = client.post(
        f"/worker/jobs/{job_id}/results",
        headers=auth,
        json={
            "dns": [
                {
                    "hostname": "www.example.com",
                    "resolved": True,
                    "ips": ["1.2.3.4"],
                }
            ]
        },
    )

    assert response.status_code == 200
    stored_last_seen = db.execute(
        "SELECT last_seen FROM subdomains "
        "WHERE program_id = %s AND hostname = %s",
        (program_id, "www.example.com"),
    ).fetchone()[0]
    assert stored_last_seen == last_seen


def test_unresolved_dns_result_preserves_the_old_answer(client, auth, db) -> None:
    program_id = make_program(db, stages=("subdomains", "dns"))
    job_id = make_job(db, program_id, status="running", stages=("dns",))
    seed_subdomain(
        db,
        program_id,
        "www.example.com",
        ips=("1.2.3.4",),
        cname="example.com",
        resolved=True,
        last_resolved_at="1 day",
        dns_checked_at="1 day",
    )
    last_seen, last_resolved_at, dns_checked_at = db.execute(
        "SELECT last_seen, last_resolved_at, dns_checked_at FROM subdomains "
        "WHERE program_id = %s AND hostname = %s",
        (program_id, "www.example.com"),
    ).fetchone()

    response = client.post(
        f"/worker/jobs/{job_id}/results",
        headers=auth,
        json={
            "dns": [
                {
                    "hostname": "www.example.com",
                    "resolved": False,
                    "dns_status": "nxdomain",
                    "ips": [],
                    "cname": None,
                }
            ]
        },
    )

    assert response.status_code == 200
    assert response.json()["no_longer_resolving"] == 1

    row = db.execute(
        "SELECT ips, cname, resolved, last_resolved_at, last_seen, dns_checked_at "
        "FROM subdomains WHERE program_id = %s AND hostname = %s",
        (program_id, "www.example.com"),
    ).fetchone()
    (
        ips,
        cname,
        resolved,
        new_last_resolved_at,
        new_last_seen,
        new_dns_checked_at,
    ) = row
    assert ips == ["1.2.3.4"]
    assert cname == "example.com"
    assert resolved is False
    assert new_last_resolved_at == last_resolved_at
    assert new_last_seen == last_seen
    assert new_dns_checked_at > dns_checked_at


def test_dns_results_count_both_directions(client, auth, db) -> None:
    program_id = make_program(db, stages=("subdomains", "dns"))
    job_id = make_job(db, program_id, status="running", stages=("dns",))
    seed_subdomain(
        db,
        program_id,
        "was-resolved.example.com",
        ips=("1.2.3.4",),
        resolved=True,
        last_resolved_at="1 day",
    )
    seed_subdomain(db, program_id, "now-resolved.example.com")

    response = client.post(
        f"/worker/jobs/{job_id}/results",
        headers=auth,
        json={
            "dns": [
                {
                    "hostname": "was-resolved.example.com",
                    "resolved": False,
                    "dns_status": "nxdomain",
                },
                {
                    "hostname": "now-resolved.example.com",
                    "resolved": True,
                    "ips": ["5.6.7.8"],
                },
            ]
        },
    )

    assert response.status_code == 200
    assert response.json()["newly_resolved"] == 1
    assert response.json()["no_longer_resolving"] == 1


def test_dns_inserts_in_scope_hosts_and_ignores_out_of_scope(
    client, auth, db
) -> None:
    program_id = make_program(db, stages=("subdomains", "dns"))
    job_id = make_job(db, program_id, status="running", stages=("dns",))

    response = client.post(
        f"/worker/jobs/{job_id}/results",
        headers=auth,
        json={
            "dns": [
                {
                    "hostname": "unknown.example.com",
                    "resolved": True,
                    "ips": ["1.2.3.4"],
                },
                {
                    "hostname": "evil.com",
                    "resolved": True,
                    "ips": ["1.2.3.4"],
                },
                {"hostname": "not a hostname", "resolved": True},
            ]
        },
    )

    assert response.status_code == 200
    assert response.json()["checked"] == 1
    assert response.json()["ignored"] == 2
    rows = db.execute(
        "SELECT hostname, sources, resolved, dns_checked_at "
        "FROM subdomains WHERE program_id = %s",
        (program_id,),
    ).fetchall()
    assert len(rows) == 1
    hostname, sources, resolved, dns_checked_at = rows[0]
    assert hostname == "unknown.example.com"
    assert sources == ["dns"]
    assert resolved is True
    assert dns_checked_at is not None


def test_dns_failure_completes_the_job_without_checking_hosts(
    client, auth, db
) -> None:
    program_id = make_program(db, stages=("subdomains", "dns"))
    job_id = make_job(db, program_id, status="running", stages=("dns",))
    seed_subdomain(
        db,
        program_id,
        "www.example.com",
        ips=("1.2.3.4",),
        resolved=True,
        last_resolved_at="1 day",
        dns_checked_at="1 day",
    )
    dns_checked_at = db.execute(
        "SELECT dns_checked_at FROM subdomains "
        "WHERE program_id = %s AND hostname = %s",
        (program_id, "www.example.com"),
    ).fetchone()[0]

    response = client.post(
        f"/worker/jobs/{job_id}/results",
        headers=auth,
        json={
            "dns": [],
            "raw": {"dns": {"status": "error", "error": "dnsx is not installed"}},
        },
    )

    assert response.status_code == 200
    status, error, newly_resolved, no_longer_resolving = db.execute(
        "SELECT status, error, newly_resolved, no_longer_resolving "
        "FROM jobs WHERE id = %s",
        (job_id,),
    ).fetchone()
    assert status == "done"
    assert error == "dnsx is not installed"
    assert (newly_resolved, no_longer_resolving) == (0, 0)

    row = db.execute(
        "SELECT dns_checked_at, resolved, ips FROM subdomains "
        "WHERE program_id = %s AND hostname = %s",
        (program_id, "www.example.com"),
    ).fetchone()
    assert row[0] == dns_checked_at
    assert row[1] is True
    assert row[2] == ["1.2.3.4"]


def test_dns_results_are_idempotent(client, auth, db) -> None:
    program_id = make_program(db, stages=("subdomains", "dns"))
    seed_subdomain(db, program_id, "www.example.com")
    first_seen, last_seen = db.execute(
        "SELECT first_seen, last_seen FROM subdomains "
        "WHERE program_id = %s AND hostname = %s",
        (program_id, "www.example.com"),
    ).fetchone()

    payload = {
        "dns": [
            {
                "hostname": "www.example.com",
                "resolved": True,
                "ips": ["1.2.3.4"],
            }
        ]
    }
    first_job = make_job(db, program_id, status="running", stages=("dns",))
    assert (
        client.post(
            f"/worker/jobs/{first_job}/results", headers=auth, json=payload
        ).status_code
        == 200
    )
    second_job = make_job(db, program_id, status="running", stages=("dns",))
    second = client.post(
        f"/worker/jobs/{second_job}/results", headers=auth, json=payload
    )
    assert second.status_code == 200
    assert second.json()["newly_resolved"] == 0
    assert second.json()["no_longer_resolving"] == 0

    count, stored_first_seen, stored_last_seen = db.execute(
        "SELECT count(*), min(first_seen), min(last_seen) FROM subdomains "
        "WHERE program_id = %s",
        (program_id,),
    ).fetchone()
    assert count == 1
    assert stored_first_seen == first_seen
    assert stored_last_seen == last_seen


def test_dns_results_reject_a_pending_job(client, auth, db) -> None:
    program_id = make_program(db, stages=("subdomains", "dns"))
    job_id = make_job(db, program_id, status="pending", stages=("dns",))

    response = client.post(
        f"/worker/jobs/{job_id}/results",
        headers=auth,
        json={"dns": []},
    )

    assert response.status_code == 409


def test_dns_results_unknown_job_returns_404(client, auth, db) -> None:
    response = client.post(
        "/worker/jobs/999999/results", headers=auth, json={"dns": []}
    )

    assert response.status_code == 404
    assert response.json() == {"detail": "job not found"}


# --- chained runs ---------------------------------------------------------


def test_chain_queues_next_stage_on_completion(client, auth, db) -> None:
    program_id = make_program(db, stages=("subdomains", "dns", "http"))
    job_id = make_job(
        db,
        program_id,
        status="running",
        stages=("subdomains",),
        remaining=("dns", "http"),
    )

    response = client.post(
        f"/worker/jobs/{job_id}/results",
        headers=auth,
        json={
            "subdomains": [
                {"hostname": "www.example.com", "sources": ["crtsh"]}
            ]
        },
    )
    assert response.status_code == 200

    assert jobs_for(db, program_id) == [
        (["subdomains"], ["dns", "http"], "done"),
        (["dns"], ["http"], "pending"),
    ]


def test_chain_stops_when_the_job_fails(client, auth, db) -> None:
    program_id = make_program(db, stages=("subdomains", "dns", "http"))
    job_id = make_job(
        db, program_id, status="running", remaining=("dns", "http")
    )

    response = client.post(
        f"/worker/jobs/{job_id}/fail",
        headers=auth,
        json={"error": "every source failed"},
    )
    assert response.status_code == 200
    assert jobs_for(db, program_id) == [
        (["subdomains"], ["dns", "http"], "failed")
    ]


def test_chain_stops_on_a_dns_tool_failure(client, auth, db) -> None:
    program_id = make_program(db, stages=("subdomains", "dns", "http"))
    job_id = make_job(
        db, program_id, status="running", stages=("dns",), remaining=("http",)
    )

    response = client.post(
        f"/worker/jobs/{job_id}/results",
        headers=auth,
        json={
            "dns": [],
            "raw": {"dns": {"status": "error", "error": "dnsx is not installed"}},
        },
    )
    assert response.status_code == 200

    # dnsx failing completes the job as done+error, but must not chain.
    assert jobs_for(db, program_id) == [(["dns"], ["http"], "done")]


def test_chain_continues_when_dns_has_no_hosts(client, auth, db) -> None:
    program_id = make_program(db, stages=("subdomains", "dns", "http"))
    job_id = make_job(
        db, program_id, status="running", stages=("dns",), remaining=("http",)
    )

    response = client.post(
        f"/worker/jobs/{job_id}/results", headers=auth, json={"dns": []}
    )
    assert response.status_code == 200

    assert jobs_for(db, program_id) == [
        (["dns"], ["http"], "done"),
        (["http"], [], "pending"),
    ]


def test_chain_continues_after_http_finds_no_eligible_hosts(client, auth, db) -> None:
    program_id = make_program(db, stages=("subdomains", "dns", "http"))
    job_id = make_job(
        db, program_id, status="running", stages=("http",), remaining=("dns",)
    )

    response = client.post(
        f"/worker/jobs/{job_id}/results",
        headers=auth,
        json={
            "http": [],
            "raw": {
                "http": {
                    "status": "ok",
                    "completed": True,
                    "checked": 0,
                    "checked_hostnames": [],
                }
            },
        },
    )
    assert response.status_code == 200

    status, error = db.execute(
        "SELECT status, error FROM jobs WHERE id = %s", (job_id,)
    ).fetchone()
    assert status == "done"
    assert "0 hosts to check" in error
    assert jobs_for(db, program_id)[1] == (["dns"], [], "pending")


def test_chain_skips_a_next_stage_that_is_already_active(client, auth, db) -> None:
    program_id = make_program(db, stages=("subdomains", "dns", "http"))
    job_id = make_job(
        db,
        program_id,
        status="running",
        stages=("subdomains",),
        remaining=("dns", "http"),
    )
    make_job(db, program_id, stages=("dns",))  # manually queued meanwhile

    response = client.post(
        f"/worker/jobs/{job_id}/results",
        headers=auth,
        json={
            "subdomains": [
                {"hostname": "www.example.com", "sources": ["crtsh"]}
            ]
        },
    )
    assert response.status_code == 200

    # No second DNS job, and the rest of the chain is dropped with it.
    assert jobs_for(db, program_id) == [
        (["subdomains"], ["dns", "http"], "done"),
        (["dns"], [], "pending"),
    ]


def test_completing_twice_does_not_chain_twice(client, auth, db) -> None:
    program_id = make_program(db, stages=("subdomains", "dns", "http"))
    job_id = make_job(
        db, program_id, status="running", remaining=("dns",)
    )
    payload = {
        "subdomains": [{"hostname": "www.example.com", "sources": ["crtsh"]}]
    }

    first = client.post(
        f"/worker/jobs/{job_id}/results", headers=auth, json=payload
    )
    assert first.status_code == 200

    second = client.post(
        f"/worker/jobs/{job_id}/results", headers=auth, json=payload
    )
    assert second.status_code == 409
    assert len(jobs_for(db, program_id)) == 2

