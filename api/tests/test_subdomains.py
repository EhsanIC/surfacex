"""Dashboard subdomain results and the "new since last scan" filter."""


def make_program(admin, scope: tuple[str, ...] = ("example.com",)) -> int:
    response = admin.post(
        "/programs", json={"name": "Acme", "scope": list(scope)}
    )
    assert response.status_code == 201
    return response.json()["id"]


def make_done_job(db, program_id: int, domain: str, age: str) -> int:
    """Insert a completed job, ``age`` being a SQL interval expression."""
    row = db.execute(
        "INSERT INTO jobs (program_id, domain, status, finished_at) "
        f"VALUES (%s, %s, 'done', now() - interval '{age}') RETURNING id",
        (program_id, domain),
    ).fetchone()
    return row[0]


def make_subdomain(
    db, program_id: int, hostname: str, job_id: int | None, age: str = "0 seconds"
) -> None:
    db.execute(
        "INSERT INTO subdomains "
        "(program_id, hostname, first_seen_job_id, first_seen) "
        f"VALUES (%s, %s, %s, now() - interval '{age}')",
        (program_id, hostname, job_id),
    )


def test_subdomains_empty(admin, db) -> None:
    program_id = make_program(admin)

    response = admin.get(f"/programs/{program_id}/subdomains")
    assert response.status_code == 200
    assert response.json() == []


def test_subdomains_unknown_program(admin, db) -> None:
    response = admin.get("/programs/999999/subdomains")
    assert response.status_code == 404


def test_new_filter_marks_only_the_latest_scan(admin, db) -> None:
    program_id = make_program(admin)

    old_job = make_done_job(db, program_id, "example.com", "1 hour")
    make_subdomain(db, program_id, "old.example.com", old_job, "2 hours")

    new_job = make_done_job(db, program_id, "example.com", "0 seconds")
    make_subdomain(db, program_id, "new.example.com", new_job)

    all_rows = admin.get(f"/programs/{program_id}/subdomains").json()
    assert {row["hostname"]: row["is_new"] for row in all_rows} == {
        "old.example.com": False,
        "new.example.com": True,
    }

    only_new = admin.get(f"/programs/{program_id}/subdomains?new=true").json()
    assert [row["hostname"] for row in only_new] == ["new.example.com"]


def test_new_is_per_domain(admin, db) -> None:
    """A fresh scan of one scope domain does not hide another domain's new rows."""
    program_id = make_program(
        admin, scope=("a.example.com", "b.example.com")
    )

    a_job = make_done_job(db, program_id, "a.example.com", "2 hours")
    make_subdomain(db, program_id, "www.a.example.com", a_job, "2 hours")

    b_job = make_done_job(db, program_id, "b.example.com", "0 seconds")
    make_subdomain(db, program_id, "www.b.example.com", b_job)

    rows = admin.get(f"/programs/{program_id}/subdomains").json()
    assert {row["hostname"]: row["is_new"] for row in rows} == {
        "www.a.example.com": True,
        "www.b.example.com": True,
    }

    only_new = admin.get(f"/programs/{program_id}/subdomains?new=true").json()
    assert {row["hostname"] for row in only_new} == {
        "www.a.example.com",
        "www.b.example.com",
    }


def test_rows_without_a_discovery_job_are_not_new(admin, db) -> None:
    """Legacy rows (no first_seen_job_id) are reported as not-new."""
    program_id = make_program(admin)
    make_subdomain(db, program_id, "www.example.com", None)

    rows = admin.get(f"/programs/{program_id}/subdomains").json()
    assert len(rows) == 1
    assert rows[0]["is_new"] is False

    only_new = admin.get(f"/programs/{program_id}/subdomains?new=true").json()
    assert only_new == []


def test_subdomain_output_includes_dns_fields(admin, db) -> None:
    program_id = make_program(admin)
    db.execute(
        "INSERT INTO subdomains "
        "(program_id, hostname, ips, cname, resolved, "
        " last_resolved_at, dns_checked_at) "
        "VALUES (%s, %s, %s, %s, %s, now(), now())",
        (program_id, "www.example.com", ["1.2.3.4"], "example.com", True),
    )

    row = admin.get(f"/programs/{program_id}/subdomains").json()[0]
    assert row["ips"] == ["1.2.3.4"]
    assert row["cname"] == "example.com"
    assert row["resolved"] is True
    assert row["last_resolved_at"] is not None
    assert row["dns_checked_at"] is not None


def test_subdomains_are_paginated(admin, db) -> None:
    program_id = make_program(admin)
    job_id = make_done_job(db, program_id, "example.com", "0 seconds")
    for host in ("a.example.com", "b.example.com", "c.example.com"):
        make_subdomain(db, program_id, host, job_id)

    first_page = admin.get(
        f"/programs/{program_id}/subdomains?limit=2"
    ).json()
    assert len(first_page) == 2

    second_page = admin.get(
        f"/programs/{program_id}/subdomains?limit=2&offset=2"
    ).json()
    assert len(second_page) == 1

    assert admin.get(
        f"/programs/{program_id}/subdomains?limit=0"
    ).status_code == 422


def test_subdomains_can_be_searched_by_hostname(admin, db) -> None:
    program_id = make_program(admin)
    job_id = make_done_job(db, program_id, "example.com", "0 seconds")
    for host in ("api.example.com", "www.example.com", "mail.other.test"):
        make_subdomain(db, program_id, host, job_id)

    rows = admin.get(
        f"/programs/{program_id}/subdomains?search=API."
    ).json()
    assert [row["hostname"] for row in rows] == ["api.example.com"]
