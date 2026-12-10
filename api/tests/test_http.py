"""Integration tests for HTTP stage ingestion against the real test database."""

import psycopg


def make_program(db: psycopg.Connection, stages: tuple[str, ...] = ("http",)) -> int:
    row = db.execute(
        "INSERT INTO programs (name, scope, enabled_stages) "
        "VALUES (%s, %s, %s) RETURNING id",
        ("HTTP Program", ["example.com"], list(stages)),
    ).fetchone()
    return row[0]


def make_job(
    db: psycopg.Connection,
    program_id: int,
    *,
    domain: str = "example.com",
    status: str = "running",
) -> int:
    row = db.execute(
        "INSERT INTO jobs (program_id, domain, status, stages) "
        "VALUES (%s, %s, %s, %s) RETURNING id",
        (program_id, domain, status, ["http"]),
    ).fetchone()
    return row[0]


def seed_subdomain(
    db: psycopg.Connection,
    program_id: int,
    hostname: str,
    *,
    resolved: bool = True,
) -> None:
    db.execute(
        "INSERT INTO subdomains (program_id, hostname, sources, resolved) "
        "VALUES (%s, %s, %s, %s)",
        (program_id, hostname, ["crtsh"], resolved),
    )


def service(
    hostname: str = "www.example.com",
    port: int = 443,
    *,
    scheme: str = "https",
    url: str | None = None,
    **overrides,
) -> dict:
    data = {
        "hostname": hostname,
        "port": port,
        "scheme": scheme,
        "url": url or f"{scheme}://{hostname}/",
        "final_url": None,
        "status_code": 200,
        "title": "Example",
        "tech": ["nginx"],
        "headers": {"server": "nginx"},
        "favicon": "123",
        "body_hash": None,
    }
    data.update(overrides)
    return data


def payload(services: list[dict], *, checked: int | None = None, status="ok") -> dict:
    raw: dict = {"status": status}
    if checked is not None:
        raw["checked"] = checked
    return {
        "stages_ran": ["http"],
        "http": services,
        "raw": {"http": raw},
    }


def http_rows(db: psycopg.Connection, program_id: int) -> list[tuple]:
    return db.execute(
        """
        SELECT hostname, port, scheme, url, final_url, status_code, title,
               tech, failed_checks, stale, wildcard, previous_title
        FROM http_services
        WHERE program_id = %s
        ORDER BY hostname, port
        """,
        (program_id,),
    ).fetchall()


def count(db: psycopg.Connection, table: str, program_id: int) -> int:
    return db.execute(
        f"SELECT count(*) FROM {table} WHERE program_id = %s", (program_id,)
    ).fetchone()[0]


def test_http_results_are_stored_and_counted(client, auth, db) -> None:
    program_id = make_program(db)
    job_id = make_job(db, program_id)

    body = payload(
        [
            service(),
            service(
                port=80,
                scheme="http",
                url="http://www.example.com/",
                final_url="https://www.example.com/",
                status_code=301,
            ),
            service(hostname="api.example.com"),
            service(hostname="evil.com"),
        ],
        checked=3,
    )

    response = client.post(
        f"/worker/jobs/{job_id}/results", headers=auth, json=body
    )

    assert response.status_code == 200, response.text
    assert response.json() == {
        "status": "ok",
        "checked": 3,
        "responded": 3,
        "new": 3,
        "updated": 0,
        "ignored": 1,
    }

    rows = http_rows(db, program_id)
    assert [(row[0], row[1]) for row in rows] == [
        ("api.example.com", 443),
        ("www.example.com", 80),
        ("www.example.com", 443),
    ]
    port_80 = rows[1]
    assert port_80[2] == "http"
    assert port_80[3] == "http://www.example.com/"
    assert port_80[4] == "https://www.example.com/"
    assert port_80[5] == 301

    status, found, new, updated, error = db.execute(
        "SELECT status, found, new, updated, error FROM jobs WHERE id = %s",
        (job_id,),
    ).fetchone()
    assert status == "done"
    assert (found, new, updated, error) == (3, 3, 0, None)


def test_http_hostnames_are_resolved_and_in_domain_only(client, auth, db) -> None:
    program_id = make_program(db)
    job_id = make_job(db, program_id)
    seed_subdomain(db, program_id, "www.example.com", resolved=True)
    seed_subdomain(db, program_id, "api.example.com", resolved=True)
    seed_subdomain(db, program_id, "dead.example.com", resolved=False)
    seed_subdomain(db, program_id, "elsewhere.test", resolved=True)

    response = client.get(f"/worker/jobs/{job_id}/hostnames", headers=auth)

    assert response.status_code == 200
    assert response.json()["hostnames"] == [
        "api.example.com",
        "www.example.com",
    ]


def test_same_host_and_port_updates_one_row_and_keeps_previous_title(
    client, auth, db
) -> None:
    program_id = make_program(db)
    first_job = make_job(db, program_id)
    first = payload([service(title="Old title")], checked=1)
    assert (
        client.post(
            f"/worker/jobs/{first_job}/results", headers=auth, json=first
        ).status_code
        == 200
    )
    first_seen = db.execute(
        "SELECT first_seen FROM http_services WHERE program_id = %s",
        (program_id,),
    ).fetchone()[0]

    second_job = make_job(db, program_id)
    second = payload([service(title="New title")], checked=1)
    response = client.post(
        f"/worker/jobs/{second_job}/results", headers=auth, json=second
    )

    assert response.json()["new"] == 0
    assert response.json()["updated"] == 1
    rows = http_rows(db, program_id)
    assert len(rows) == 1
    assert rows[0][6] == "New title"
    assert rows[0][11] == "Old title"
    assert (
        db.execute(
            "SELECT first_seen FROM http_services WHERE program_id = %s",
            (program_id,),
        ).fetchone()[0]
        == first_seen
    )


def test_service_goes_stale_after_three_misses_and_recovers(client, auth, db) -> None:
    program_id = make_program(db)
    first_job = make_job(db, program_id)
    client.post(
        f"/worker/jobs/{first_job}/results",
        headers=auth,
        json=payload([service()], checked=1),
    )

    for index in range(3):
        job_id = make_job(db, program_id)
        response = client.post(
            f"/worker/jobs/{job_id}/results",
            headers=auth,
            json=payload([], checked=1),
        )
        assert response.status_code == 200
        failed, stale = db.execute(
            "SELECT failed_checks, stale FROM http_services "
            "WHERE program_id = %s",
            (program_id,),
        ).fetchone()
        assert failed == index + 1
        assert stale is (index + 1 >= 3)

    # It is still there, not deleted.
    assert count(db, "http_services", program_id) == 1

    recovery_job = make_job(db, program_id)
    client.post(
        f"/worker/jobs/{recovery_job}/results",
        headers=auth,
        json=payload([service()], checked=1),
    )
    failed, stale = db.execute(
        "SELECT failed_checks, stale FROM http_services WHERE program_id = %s",
        (program_id,),
    ).fetchone()
    assert (failed, stale) == (0, False)


def test_zero_targets_does_not_mark_services_stale(client, auth, db) -> None:
    """HTTP queued before DNS ran must not age existing services."""
    program_id = make_program(db)
    first_job = make_job(db, program_id)
    client.post(
        f"/worker/jobs/{first_job}/results",
        headers=auth,
        json=payload([service()], checked=1),
    )

    empty_job = make_job(db, program_id)
    response = client.post(
        f"/worker/jobs/{empty_job}/results",
        headers=auth,
        json=payload([], checked=0),
    )

    assert response.status_code == 200
    assert response.json()["checked"] == 0
    failed, stale = db.execute(
        "SELECT failed_checks, stale FROM http_services WHERE program_id = %s",
        (program_id,),
    ).fetchone()
    assert (failed, stale) == (0, False)


def test_tool_error_does_not_touch_service_state(client, auth, db) -> None:
    program_id = make_program(db)
    first_job = make_job(db, program_id)
    client.post(
        f"/worker/jobs/{first_job}/results",
        headers=auth,
        json=payload([service()], checked=1),
    )

    failing = make_job(db, program_id)
    response = client.post(
        f"/worker/jobs/{failing}/results",
        headers=auth,
        json={
            "stages_ran": ["http"],
            "http": [],
            "raw": {"http": {"status": "error", "error": "httpx exited 1"}},
        },
    )

    assert response.status_code == 200
    failed, stale = db.execute(
        "SELECT failed_checks, stale FROM http_services WHERE program_id = %s",
        (program_id,),
    ).fetchone()
    assert (failed, stale) == (0, False)
    job = db.execute(
        "SELECT status, error FROM jobs WHERE id = %s", (failing,)
    ).fetchone()
    assert job[0] == "done"
    assert "httpx exited 1" in job[1]


def test_shared_body_hashes_are_flagged_wildcard(client, admin, auth, db) -> None:
    program_id = make_program(db)
    hosts = [f"h{index}.example.com" for index in range(10)]
    services = [service(hostname=host, body_hash="parked") for host in hosts]
    job_id = make_job(db, program_id)

    response = client.post(
        f"/worker/jobs/{job_id}/results",
        headers=auth,
        json=payload(services, checked=len(hosts)),
    )

    assert response.status_code == 200
    flagged = db.execute(
        "SELECT count(*) FROM http_services "
        "WHERE program_id = %s AND wildcard",
        (program_id,),
    ).fetchone()[0]
    assert flagged == 10

    # The dashboard read model exposes both the services and the flag.
    admin_response = admin.get(f"/programs/{program_id}/http")
    assert admin_response.status_code == 200
    assert len(admin_response.json()) == 10
    assert all(item["wildcard"] for item in admin_response.json())


def test_invalid_services_are_not_stored(client, auth, db) -> None:
    program_id = make_program(db)
    job_id = make_job(db, program_id)

    response = client.post(
        f"/worker/jobs/{job_id}/results",
        headers=auth,
        json=payload(
            [
                service(hostname="not a host"),
                service(scheme="ftp"),
                service(url="javascript:alert(1)"),
            ],
            checked=1,
        ),
    )

    assert response.status_code == 200
    assert response.json()["responded"] == 0
    assert count(db, "http_services", program_id) == 0
