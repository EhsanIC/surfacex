"""Dashboard program endpoints."""


def test_list_programs_empty(admin, db) -> None:
    response = admin.get("/programs")
    assert response.status_code == 200
    assert response.json() == []


def test_create_program_normalizes_scope(admin, db) -> None:
    response = admin.post(
        "/programs",
        json={"name": "Acme", "scope": ["Example.com.", "*.api.example.com"]},
    )
    assert response.status_code == 201
    body = response.json()
    assert body["id"] > 0
    assert body["name"] == "Acme"
    assert body["scope"] == ["example.com", "api.example.com"]
    assert body["enabled_stages"] == ["subdomains", "dns", "http"]
    assert body["created_at"]


def test_create_program_rejects_empty_scope(admin, db) -> None:
    response = admin.post("/programs", json={"name": "Acme", "scope": []})
    assert response.status_code == 422


def test_create_program_rejects_invalid_scope(admin, db) -> None:
    response = admin.post("/programs", json={"name": "Acme", "scope": ["not a host"]})
    assert response.status_code == 400
    assert response.json() == {
        "detail": "scope must contain at least one valid domain"
    }


def test_list_programs_returns_created(admin, db) -> None:
    admin.post("/programs", json={"name": "Acme", "scope": ["example.com"]})
    admin.post("/programs", json={"name": "Globex", "scope": ["globex.com"]})

    response = admin.get("/programs")
    assert response.status_code == 200
    assert [p["name"] for p in response.json()] == ["Acme", "Globex"]


def test_list_programs_includes_host_counts(admin, db) -> None:
    with_service = make_program(admin, ["example.com"])
    db.execute(
        """
        INSERT INTO subdomains (program_id, hostname, sources)
        VALUES (%s, 'www.example.com', %s)
        """,
        (with_service, ["crtsh"]),
    )
    db.execute(
        """
        INSERT INTO subdomains (program_id, hostname, sources)
        VALUES (%s, 'api.example.com', %s)
        """,
        (with_service, ["crtsh"]),
    )
    db.execute(
        """
        INSERT INTO http_services
            (program_id, hostname, port, scheme, url, status_code)
        VALUES (%s, 'www.example.com', 443, 'https',
                'https://www.example.com/', 200)
        """,
        (with_service,),
    )

    programs = {p["id"]: p for p in admin.get("/programs").json()}
    assert programs[with_service]["hosts_count"] == 2
    assert programs[with_service]["live_count"] == 1


def test_programs_are_stored(admin, db) -> None:
    admin.post("/programs", json={"name": "Acme", "scope": ["example.com"]})
    row = db.execute(
        "SELECT name, scope, enabled_stages FROM programs"
    ).fetchone()
    assert row == (
        "Acme",
        ["example.com"],
        ["subdomains", "dns", "http"],
    )


# --- scope editor ---------------------------------------------------------


def make_program(admin, scope: list[str]) -> int:
    response = admin.post("/programs", json={"name": "Acme", "scope": scope})
    assert response.status_code == 201
    return response.json()["id"]


def test_replace_scope_normalizes_and_preserves_order(admin, db) -> None:
    program_id = make_program(admin, ["example.com"])

    response = admin.put(
        f"/programs/{program_id}/scope",
        json={"domains": ["B.example.com.", "*.api.example.com", "a.test"]},
    )
    assert response.status_code == 200
    assert response.json()["scope"] == [
        "b.example.com",
        "api.example.com",
        "a.test",
    ]


def test_replace_scope_can_remove_a_domain(admin, db) -> None:
    program_id = make_program(admin, ["example.com", "example.org"])

    response = admin.put(
        f"/programs/{program_id}/scope",
        json={"domains": ["example.org"]},
    )
    assert response.status_code == 200
    assert response.json()["scope"] == ["example.org"]

    stored = db.execute(
        "SELECT scope FROM programs WHERE id = %s", (program_id,)
    ).fetchone()
    assert stored == (["example.org"],)


def test_replace_scope_dedupes_and_ignores_blank_lines(admin, db) -> None:
    program_id = make_program(admin, ["example.com"])

    response = admin.put(
        f"/programs/{program_id}/scope",
        json={"domains": ["example.com", " EXAMPLE.com ", "", "   "]},
    )
    assert response.status_code == 200
    assert response.json()["scope"] == ["example.com"]


def test_replace_scope_rejects_invalid_domains(admin, db) -> None:
    program_id = make_program(admin, ["example.com"])

    response = admin.put(
        f"/programs/{program_id}/scope",
        json={"domains": ["example.com", "not a host"]},
    )
    assert response.status_code == 400
    assert response.json() == {"detail": "invalid domain(s): not a host"}


def test_replace_scope_rejects_empty_and_blank_lists(admin, db) -> None:
    program_id = make_program(admin, ["example.com"])

    empty = admin.put(f"/programs/{program_id}/scope", json={"domains": []})
    assert empty.status_code == 422

    blank = admin.put(
        f"/programs/{program_id}/scope", json={"domains": ["", "  "]}
    )
    assert blank.status_code == 400
    assert blank.json() == {
        "detail": "scope must contain at least one valid domain"
    }


def test_replace_scope_unknown_program(admin, db) -> None:
    response = admin.put(
        "/programs/999999/scope", json={"domains": ["example.com"]}
    )
    assert response.status_code == 404
    assert response.json() == {"detail": "program not found"}


def test_replace_scope_is_public(anon_client, db) -> None:
    created = anon_client.post(
        "/programs", json={"name": "public", "scope": ["example.com"]}
    )
    assert created.status_code == 201
    program_id = created.json()["id"]

    response = anon_client.put(
        f"/programs/{program_id}/scope", json={"domains": ["example.org"]}
    )
    assert response.status_code == 200
    assert response.json()["scope"] == ["example.org"]
