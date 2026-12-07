"""Dashboard login and route protection."""

from conftest import ADMIN_PASSWORD, ADMIN_USERNAME
from services import rate_limit


def test_login_with_valid_credentials(client, db) -> None:
    response = client.post(
        "/auth/login",
        json={"username": ADMIN_USERNAME, "password": ADMIN_PASSWORD},
    )
    assert response.status_code == 200
    assert response.json() == {"ok": True}


def test_login_with_wrong_password(client, db) -> None:
    response = client.post(
        "/auth/login",
        json={"username": ADMIN_USERNAME, "password": "wrong"},
    )
    assert response.status_code == 401
    assert response.json() == {"detail": "invalid credentials"}


def test_health_reports_request_timing(anon_client) -> None:
    response = anon_client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert float(response.headers["x-process-time-ms"]) >= 0


def test_me_requires_login(anon_client, db) -> None:
    response = anon_client.get("/auth/me")
    assert response.status_code == 401
    assert response.json() == {"detail": "admin login required"}


def test_me_returns_the_admin_identity(admin, db) -> None:
    response = admin.get("/auth/me")
    assert response.status_code == 200
    assert response.json() == {"ok": True, "username": ADMIN_USERNAME}


def test_logout_clears_the_session(admin, db) -> None:
    assert admin.get("/auth/me").status_code == 200

    logout = admin.post("/auth/logout")
    assert logout.status_code == 200
    assert logout.json() == {"ok": True}

    assert admin.get("/auth/me").status_code == 401
    assert admin.get("/programs").status_code == 401


def test_logout_is_safe_without_a_session(anon_client, db) -> None:
    response = anon_client.post("/auth/logout")
    assert response.status_code == 200
    assert response.json() == {"ok": True}


def test_programs_require_login(anon_client, db) -> None:
    response = anon_client.get("/programs")
    assert response.status_code == 401


def test_jobs_require_login(anon_client, db) -> None:
    assert anon_client.get("/jobs").status_code == 401
    assert anon_client.post("/jobs", json={"program_id": 1}).status_code == 401


def test_subdomains_require_login(anon_client, db) -> None:
    assert anon_client.get("/programs/1/subdomains").status_code == 401


def test_login_is_rate_limited_after_repeated_failures(client, db) -> None:
    for _ in range(rate_limit.MAX_FAILURES):
        response = client.post(
            "/auth/login",
            json={"username": ADMIN_USERNAME, "password": "wrong"},
        )
        assert response.status_code == 401

    response = client.post(
        "/auth/login",
        json={"username": ADMIN_USERNAME, "password": ADMIN_PASSWORD},
    )
    assert response.status_code == 429


def test_successful_login_clears_failures(client, db) -> None:
    for _ in range(rate_limit.MAX_FAILURES - 1):
        client.post(
            "/auth/login",
            json={"username": ADMIN_USERNAME, "password": "wrong"},
        )

    ok = client.post(
        "/auth/login",
        json={"username": ADMIN_USERNAME, "password": ADMIN_PASSWORD},
    )
    assert ok.status_code == 200

    again = client.post(
        "/auth/login",
        json={"username": ADMIN_USERNAME, "password": ADMIN_PASSWORD},
    )
    assert again.status_code == 200
