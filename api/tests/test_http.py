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
        "INSERT INTO subdomains "
        "(program_id, hostname, sources, resolved, last_resolved_at) "
        "VALUES (%s, %s, %s, %s, CASE WHEN %s THEN now() END)",
        (
            program_id,
            hostname,
            ["crtsh"],
            resolved,
            resolved,
        ),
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
        "content_length": None,
    }
    data.update(overrides)
    return data


def payload(
    services: list[dict],
    *,
    checked: int | None = None,
    status="ok",
    checked_hostnames: list[str] | None = None,
    ports: tuple[int, ...] = (80, 443),
    completed: bool = True,
) -> dict:
    raw: dict = {
        "status": status,
        "completed": completed,
        "ports": list(ports),
    }
    if checked is not None:
        raw["checked"] = checked
    if checked_hostnames is not None:
        raw["checked_hostnames"] = list(checked_hostnames)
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

    # Title changes are debounced (change tracking): the first run with a
    # new title only pends it, the second consecutive run promotes it.
    second_job = make_job(db, program_id)
    second = payload([service(title="New title")], checked=1)
    response = client.post(
        f"/worker/jobs/{second_job}/results", headers=auth, json=second
    )

    assert response.json()["new"] == 0
    assert response.json()["updated"] == 1
    rows = http_rows(db, program_id)
    assert len(rows) == 1
    assert rows[0][6] == "Old title"
    assert rows[0][11] is None
    pending = db.execute(
        "SELECT pending_title FROM http_services WHERE program_id = %s",
        (program_id,),
    ).fetchone()[0]
    assert pending == "New title"

    third_job = make_job(db, program_id)
    third = payload([service(title="New title")], checked=1)
    response = client.post(
        f"/worker/jobs/{third_job}/results", headers=auth, json=third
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
            json=payload(
                [],
                checked=1,
                checked_hostnames=["www.example.com"],
            ),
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
        json=payload([], checked=0, checked_hostnames=[]),
    )

    assert response.status_code == 200
    assert response.json()["checked"] == 0
    job = db.execute(
        "SELECT error FROM jobs WHERE id = %s", (empty_job,)
    ).fetchone()
    assert "run DNS first" in job[0]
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

def service_state(db: psycopg.Connection, program_id: int) -> dict[str, tuple]:
    rows = db.execute(
        "SELECT hostname, port, failed_checks, stale, last_failure_reason "
        "FROM http_services WHERE program_id = %s",
        (program_id,),
    ).fetchall()
    return {(row[0], row[1]): row[2:] for row in rows}


def test_only_checked_hosts_age_and_unchecked_stay_untouched(
    client, auth, db
) -> None:
    program_id = make_program(db)
    first_job = make_job(db, program_id)
    client.post(
        f"/worker/jobs/{first_job}/results",
        headers=auth,
        json=payload(
            [
                service(hostname="checked.example.com"),
                service(hostname="untouched.example.com"),
            ],
            checked=2,
        ),
    )

    job_id = make_job(db, program_id)
    response = client.post(
        f"/worker/jobs/{job_id}/results",
        headers=auth,
        json=payload(
            [],
            checked=1,
            checked_hostnames=["checked.example.com"],
        ),
    )

    assert response.status_code == 200
    state = service_state(db, program_id)
    assert state[("checked.example.com", 443)][0] == 1
    assert state[("checked.example.com", 443)][2] == "no_response"
    assert state[("untouched.example.com", 443)][0] == 0


def test_partial_run_does_not_age_services(client, auth, db) -> None:
    program_id = make_program(db)
    first_job = make_job(db, program_id)
    client.post(
        f"/worker/jobs/{first_job}/results",
        headers=auth,
        json=payload([service()], checked=1),
    )

    cancelled = make_job(db, program_id)
    response = client.post(
        f"/worker/jobs/{cancelled}/results",
        headers=auth,
        json=payload(
            [],
            checked=1,
            checked_hostnames=["www.example.com"],
            completed=False,
        ),
    )

    assert response.status_code == 200
    state = service_state(db, program_id)
    assert state[("www.example.com", 443)][0] == 0


def test_only_probed_ports_can_go_stale(client, auth, db) -> None:
    program_id = make_program(db)
    first_job = make_job(db, program_id)
    client.post(
        f"/worker/jobs/{first_job}/results",
        headers=auth,
        json=payload([service(port=443)], checked=1),
    )

    port_80_only = make_job(db, program_id)
    client.post(
        f"/worker/jobs/{port_80_only}/results",
        headers=auth,
        json=payload(
            [],
            checked=1,
            checked_hostnames=["www.example.com"],
            ports=(80,),
        ),
    )

    state = service_state(db, program_id)
    assert state[("www.example.com", 443)][0] == 0


def test_job_reports_checked_and_responded(client, admin, auth, db) -> None:
    program_id = make_program(db)
    job_id = make_job(db, program_id)
    client.post(
        f"/worker/jobs/{job_id}/results",
        headers=auth,
        json=payload([service()], checked=4, checked_hostnames=["www.example.com"]),
    )

    checked, responded = db.execute(
        "SELECT checked, responded FROM jobs WHERE id = %s", (job_id,)
    ).fetchone()
    assert (checked, responded) == (4, 1)

    body = admin.get(f"/jobs/{job_id}").json()
    assert body["checked"] == 4
    assert body["responded"] == 1


def test_dns_recency_window_excludes_old_resolutions(client, auth, db) -> None:
    program_id = make_program(db)
    job_id = make_job(db, program_id)
    seed_subdomain(db, program_id, "recent.example.com", resolved=True)
    seed_subdomain(db, program_id, "stale.example.com", resolved=True)
    db.execute(
        "UPDATE subdomains SET last_resolved_at = now() - interval '60 days' "
        "WHERE hostname = %s",
        ("stale.example.com",),
    )

    response = client.get(f"/worker/jobs/{job_id}/hostnames", headers=auth)

    assert response.status_code == 200
    assert response.json()["hostnames"] == ["recent.example.com"]


def test_wildcard_uses_signature_share_not_exact_body_hash(
    client, auth, db
) -> None:
    # 10 parked services out of 50 is 20% of the domain: below the share bar.
    program_id = make_program(db)
    parked = [
        service(hostname=f"parked{index}.example.com", title="Parked", favicon="1")
        for index in range(10)
    ]
    unique = [
        service(
            hostname=f"unique{index}.example.com",
            title=f"Unique {index}",
            favicon=str(index),
        )
        for index in range(40)
    ]
    job_id = make_job(db, program_id)
    client.post(
        f"/worker/jobs/{job_id}/results",
        headers=auth,
        json=payload(parked + unique, checked=50),
    )

    flagged = db.execute(
        "SELECT count(*) FROM http_services WHERE program_id = %s AND wildcard",
        (program_id,),
    ).fetchone()[0]
    assert flagged == 0

    # A second program where the same signature covers 25% is flagged.
    crowded_id = make_program(db, ("http",))
    crowded = [
        service(hostname=f"parked{index}.example.com", title="Parked", favicon="1")
        for index in range(10)
    ] + [
        service(
            hostname=f"other{index}.example.com",
            title=f"Other {index}",
            favicon=str(index),
        )
        for index in range(30)
    ]
    crowded_job = make_job(db, crowded_id)
    client.post(
        f"/worker/jobs/{crowded_job}/results",
        headers=auth,
        json=payload(crowded, checked=40),
    )

    flagged = db.execute(
        "SELECT count(*) FROM http_services WHERE program_id = %s AND wildcard",
        (crowded_id,),
    ).fetchone()[0]
    assert flagged == 10


def test_port_80_redirect_to_the_443_service_is_flagged(client, auth, db) -> None:
    program_id = make_program(db)
    job_id = make_job(db, program_id)
    client.post(
        f"/worker/jobs/{job_id}/results",
        headers=auth,
        json=payload(
            [
                service(port=443, scheme="https", url="https://www.example.com/"),
                service(
                    port=80,
                    scheme="http",
                    url="http://www.example.com/",
                    final_url="https://www.example.com/",
                    status_code=301,
                ),
            ],
            checked=1,
        ),
    )

    rows = db.execute(
        "SELECT port, redirects_to_sibling FROM http_services "
        "WHERE program_id = %s ORDER BY port",
        (program_id,),
    ).fetchall()
    assert rows == [(80, True), (443, False)]


def test_http_read_model_filters_and_summary(client, admin, auth, db) -> None:
    program_id = make_program(db)
    job_id = make_job(db, program_id)
    client.post(
        f"/worker/jobs/{job_id}/results",
        headers=auth,
        json=payload(
            [
                service(
                    hostname="a.example.com",
                    title="Alpha",
                    tech=["nginx"],
                    status_code=200,
                ),
                service(
                    hostname="b.example.com",
                    port=80,
                    scheme="http",
                    url="http://b.example.com/",
                    title="Beta",
                    tech=["apache"],
                    status_code=301,
                ),
                service(
                    hostname="c.example.com",
                    title="Gamma",
                    tech=["nginx"],
                    status_code=403,
                ),
            ],
            checked=3,
        ),
    )
    db.execute(
        "UPDATE http_services SET stale = true, wildcard = true "
        "WHERE program_id = %s AND hostname = 'b.example.com'",
        (program_id,),
    )

    def hostnames(query: str) -> list[str]:
        response = admin.get(f"/programs/{program_id}/http?{query}")
        assert response.status_code == 200, response.text
        return [item["hostname"] for item in response.json()]

    assert hostnames("port=80") == ["b.example.com"]
    assert hostnames("status_code=403") == ["c.example.com"]
    assert hostnames("tech=nginx") == ["a.example.com", "c.example.com"]
    assert hostnames("search=b.") == ["b.example.com"]
    assert hostnames("stale=true") == ["b.example.com"]
    assert hostnames("wildcard=true") == ["b.example.com"]

    sorted_status = admin.get(
        f"/programs/{program_id}/http?sort=status&order=desc"
    ).json()
    assert [item["status_code"] for item in sorted_status] == [403, 301, 200]

    summary = admin.get(f"/programs/{program_id}/http-summary")
    assert summary.status_code == 200
    body = summary.json()
    assert body["total"] == 3
    assert body["stale"] == 1
    assert body["live"] == 2
    assert body["wildcard"] == 1
    assert body["new"] == 3
    assert body["changed"] == 0
    assert body["last_job_id"] == job_id
    assert body["last_checked"] == 3
    assert body["last_responded"] == 3


def test_redirect_and_final_url_are_normalized(client, auth, db) -> None:
    program_id = make_program(db)
    job_id = make_job(db, program_id)
    client.post(
        f"/worker/jobs/{job_id}/results",
        headers=auth,
        json=payload(
            [
                service(
                    url="HTTPS://WWW.Example.com:443/a?b=1#frag",
                    final_url="HTTPS://WWW.Example.com:443/home#frag",
                )
            ],
            checked=1,
        ),
    )

    scheme, url, final_url = db.execute(
        "SELECT scheme, url, final_url FROM http_services WHERE program_id = %s",
        (program_id,),
    ).fetchone()
    assert scheme == "https"
    assert url == "https://www.example.com/a?b=1"
    assert final_url == "https://www.example.com/home"


def test_latest_http_job_marks_new_and_changed(client, admin, auth, db) -> None:
    program_id = make_program(db)
    first_job = make_job(db, program_id)
    client.post(
        f"/worker/jobs/{first_job}/results",
        headers=auth,
        json=payload(
            [
                service(hostname="a.example.com", title="Alpha"),
                service(hostname="b.example.com", title="Beta"),
            ],
            checked=2,
        ),
    )

    # a.example.com changes status (immediate) and title (debounced: the
    # stored title only promotes on the second consecutive run, so the
    # latest-job "changed" marker here is driven by the status change).
    second_job = make_job(db, program_id)
    client.post(
        f"/worker/jobs/{second_job}/results",
        headers=auth,
        json=payload(
            [
                service(hostname="a.example.com", title="Alpha v2", status_code=503),
                service(hostname="c.example.com", title="Gamma"),
            ],
            checked=3,
        ),
    )

    rows = admin.get(f"/programs/{program_id}/http").json()
    by_host = {item["hostname"]: item for item in rows}
    assert by_host["a.example.com"]["changed"] is True
    assert by_host["a.example.com"]["is_new"] is False
    assert by_host["c.example.com"]["is_new"] is True
    assert by_host["c.example.com"]["changed"] is False
    # b did not answer the latest run, so it is neither new nor changed.
    assert by_host["b.example.com"]["is_new"] is False
    assert by_host["b.example.com"]["changed"] is False

    summary = admin.get(f"/programs/{program_id}/http-summary").json()
    assert summary["new"] == 1
    assert summary["changed"] == 1
    assert summary["last_job_id"] == second_job


def test_scheme_tiebreak_prefers_the_port_convention(client, auth, db) -> None:
    program_id = make_program(db)
    job_id = make_job(db, program_id)
    client.post(
        f"/worker/jobs/{job_id}/results",
        headers=auth,
        json=payload(
            [
                service(
                    hostname="www.example.com",
                    port=80,
                    scheme="https",
                    url="https://www.example.com/",
                ),
                service(
                    hostname="www.example.com",
                    port=80,
                    scheme="http",
                    url="http://www.example.com/",
                ),
                service(
                    hostname="www.example.com",
                    port=443,
                    scheme="https",
                    url="https://www.example.com/",
                ),
            ],
            checked=1,
        ),
    )

    rows = db.execute(
        "SELECT port, scheme FROM http_services "
        "WHERE program_id = %s ORDER BY port",
        (program_id,),
    ).fetchall()
    assert rows == [(80, "http"), (443, "https")]
