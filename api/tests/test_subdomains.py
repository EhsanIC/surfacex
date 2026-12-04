"""Dashboard subdomain results and the "new since last scan" filter."""


def make_program(admin) -> int:
    response = admin.post(
        "/programs", json={"name": "Acme", "scope": ["example.com"]}
    )
    assert response.status_code == 201
    return response.json()["id"]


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

    # An older completed scan, with a hostname first seen before it.
    db.execute(
        "INSERT INTO jobs (program_id, domain, status, finished_at) "
        "VALUES (%s, %s, 'done', now() - interval '1 hour')",
        (program_id, "example.com"),
    )
    db.execute(
        "INSERT INTO subdomains (program_id, hostname, first_seen) "
        "VALUES (%s, %s, now() - interval '2 hours')",
        (program_id, "old.example.com"),
    )

    # The latest completed scan, with a hostname first seen now.
    db.execute(
        "INSERT INTO jobs (program_id, domain, status, finished_at) "
        "VALUES (%s, %s, 'done', now())",
        (program_id, "example.com"),
    )
    db.execute(
        "INSERT INTO subdomains (program_id, hostname, first_seen) "
        "VALUES (%s, %s, now())",
        (program_id, "new.example.com"),
    )

    all_rows = admin.get(f"/programs/{program_id}/subdomains").json()
    assert {row["hostname"]: row["is_new"] for row in all_rows} == {
        "old.example.com": False,
        "new.example.com": True,
    }

    only_new = admin.get(f"/programs/{program_id}/subdomains?new=true").json()
    assert [row["hostname"] for row in only_new] == ["new.example.com"]


def test_all_rows_are_new_without_a_completed_scan(admin, db) -> None:
    program_id = make_program(admin)
    db.execute(
        "INSERT INTO subdomains (program_id, hostname) VALUES (%s, %s)",
        (program_id, "www.example.com"),
    )

    rows = admin.get(f"/programs/{program_id}/subdomains").json()
    assert len(rows) == 1
    assert rows[0]["is_new"] is True

    only_new = admin.get(f"/programs/{program_id}/subdomains?new=true").json()
    assert [row["hostname"] for row in only_new] == ["www.example.com"]
