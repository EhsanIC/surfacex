"""Integration tests for the worker endpoints against the real test database.

Fixtures are inserted with plain SQL (no mocking) so the tests exercise the
actual scope checks, upserts and job-state transitions.
"""

import psycopg


def make_program(db: psycopg.Connection, scope: tuple[str, ...] = ("example.com",)) -> int:
    """Insert a program and return its id."""
    row = db.execute(
        "INSERT INTO programs (name, scope) VALUES (%s, %s) RETURNING id",
        ("Test Program", list(scope)),
    ).fetchone()
    return row[0]


def make_job(
    db: psycopg.Connection,
    program_id: int,
    domain: str = "example.com",
    status: str = "pending",
) -> int:
    """Insert a scan job and return its id."""
    row = db.execute(
        "INSERT INTO jobs (program_id, domain, status) VALUES (%s, %s, %s) RETURNING id",
        (program_id, domain, status),
    ).fetchone()
    return row[0]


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
            {"hostname": "WWW.Example.com", "source": "subfinder"},
            {"hostname": "www.example.com.", "source": "crtsh"},
            {"hostname": "*.api.example.com", "source": "SubFinder"},
            {"hostname": "evil.com", "source": "crtsh"},
            {"hostname": "notexample.com", "source": "crtsh"},
            {"hostname": "not a hostname", "source": "crtsh"},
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
        json={"subdomains": [{"hostname": "www.example.com", "source": "subfinder"}]},
    )
    assert response.status_code == 409
    assert "pending" in response.json()["detail"]
    assert subdomains_for(db, program_id) == []


def test_results_unknown_job_returns_404(client, auth, db) -> None:
    response = client.post(
        "/worker/jobs/999999/results",
        headers=auth,
        json={"subdomains": [{"hostname": "www.example.com", "source": "subfinder"}]},
    )
    assert response.status_code == 404
    assert response.json() == {"detail": "job not found"}


def test_second_scan_reports_only_updates(client, auth, db) -> None:
    program_id = make_program(db)
    hosts = [
        {"hostname": "www.example.com", "source": "subfinder"},
        {"hostname": "api.example.com", "source": "subfinder"},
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
                {"hostname": "www.example.com", "source": "crtsh"},
                {"hostname": "API.example.com.", "source": "subfinder"},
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
        json={"subdomains": [{"hostname": "www.example.com", "source": "subfinder"}]},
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
