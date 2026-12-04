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
    assert body["enabled_stages"] == ["subdomains"]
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


def test_programs_are_stored(admin, db) -> None:
    admin.post("/programs", json={"name": "Acme", "scope": ["example.com"]})
    row = db.execute(
        "SELECT name, scope, enabled_stages FROM programs"
    ).fetchone()
    assert row == ("Acme", ["example.com"], ["subdomains"])
