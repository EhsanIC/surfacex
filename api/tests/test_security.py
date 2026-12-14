"""Deployment-hardening checks: credential separation, CORS, headers, limits."""

from contextlib import contextmanager

import psycopg
import pytest

from db import pool as pool_module
from middleware import body_limit
from services import rate_limit


# --- credential matrix ------------------------------------------------------


def test_dashboard_routes_reject_missing_and_worker_credentials(anon_client, auth, db) -> None:
    # anon_client has no session cookie (the shared client may be logged in
    # by an earlier test in the suite).
    assert anon_client.get("/programs").status_code == 401
    # The worker token is not a dashboard session, and vice versa.
    assert anon_client.get("/programs", headers=auth).status_code == 401


def test_dashboard_routes_accept_admin_session(admin, db) -> None:
    response = admin.get("/programs")
    assert response.status_code == 200


def test_worker_routes_reject_missing_and_admin_credentials(admin, auth, db) -> None:
    # The admin fixture leaves a session cookie on the shared client; a
    # session alone must never satisfy the worker-token check.
    assert admin.get("/worker/jobs/next").status_code == 401
    assert admin.get("/worker/jobs/next", headers=auth).status_code == 204


def test_public_demo_mode_opens_dashboard_but_not_worker_routes(
    anon_client, auth, db, monkeypatch
) -> None:
    """Portfolio mode: no login needed for the panel; worker auth stays on."""
    from services import auth as auth_service

    monkeypatch.setattr(auth_service, "PUBLIC_DEMO_MODE", True)

    assert anon_client.get("/programs").status_code == 200
    me = anon_client.get("/auth/me")
    assert me.status_code == 200
    assert me.json()["username"]

    # The shared-secret boundary is untouched by demo mode.
    assert anon_client.get("/worker/jobs/next").status_code == 401
    assert anon_client.get("/worker/jobs/next", headers=auth).status_code == 204


def test_health_is_public_and_leaks_nothing(client) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_interactive_docs_are_disabled_by_default(client) -> None:
    assert client.get("/docs").status_code == 404
    assert client.get("/openapi.json").status_code == 404


# --- headers and CORS -------------------------------------------------------


def test_security_headers_present(client) -> None:
    response = client.get("/health")
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert response.headers["x-frame-options"] == "DENY"
    assert "max-age=" in response.headers["strict-transport-security"]
    assert "frame-ancestors 'none'" in response.headers["content-security-policy"]


def test_cors_allows_only_the_configured_origin(client) -> None:
    allowed = client.get("/health", headers={"Origin": "http://localhost:3000"})
    assert allowed.headers.get("access-control-allow-origin") == "http://localhost:3000"
    assert "origin" in allowed.headers.get("vary", "").lower()
    # Credentials are never needed cross-origin (the browser only calls the
    # same-origin rewrite), so the header must stay absent.
    assert "access-control-allow-credentials" not in allowed.headers

    evil = client.get("/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in evil.headers

    preflight = client.options(
        "/programs",
        headers={
            "Origin": "https://evil.example",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert preflight.status_code == 400
    assert "access-control-allow-origin" not in preflight.headers


def test_cors_preflight_returns_only_the_configured_methods_and_headers(client) -> None:
    preflight = client.options(
        "/programs",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )

    assert preflight.status_code == 200
    assert preflight.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert "origin" in preflight.headers.get("vary", "").lower()
    methods = {
        method.strip()
        for method in preflight.headers["access-control-allow-methods"].split(",")
    }
    assert methods == {"GET", "POST", "PUT", "DELETE", "HEAD", "OPTIONS"}
    # Only Content-Type is configured; Starlette adds the CORS-safelisted
    # request headers (Accept, Accept-Language, Content-Language) itself.
    # Nothing requested is reflected beyond that fixed set.
    assert {
        header.strip()
        for header in preflight.headers["access-control-allow-headers"].split(",")
    } == {"Accept", "Accept-Language", "Content-Language", "Content-Type"}
    assert preflight.headers["access-control-max-age"] == "600"
    assert "access-control-allow-credentials" not in preflight.headers

    # Methods the API does not use from the browser are refused...
    patch = client.options(
        "/programs",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "PATCH",
        },
    )
    assert patch.status_code == 400

    # ...and so are arbitrary requested headers (nothing is reflected).
    evil_header = client.options(
        "/programs",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "x-evil-header",
        },
    )
    assert evil_header.status_code == 400


def test_cors_request_without_origin_is_unaffected(client) -> None:
    # curl and the worker send no Origin: CORS must not touch them.
    response = client.get("/health")
    assert response.status_code == 200
    assert "access-control-allow-origin" not in response.headers


def test_cors_origins_parsing_normalizes_and_denies_by_default() -> None:
    import main

    assert main._parse_cors_allowed_origins("") == []
    assert main._parse_cors_allowed_origins("  , ,  ") == []
    assert main._parse_cors_allowed_origins(
        " https://EXAMPLE.com:443/, http://localhost:3000, "
    ) == ["https://example.com", "http://localhost:3000"]
    # Non-default ports are part of the origin and are kept.
    assert main._parse_cors_allowed_origins("https://example.com:8443") == [
        "https://example.com:8443"
    ]


def test_cors_origins_rejects_wildcards_and_malformed_entries() -> None:
    import main

    cases = [
        ("*", "wildcard"),
        ("https://*.vercel.app", "wildcard"),
        ("localhost:3000", "scheme must be http or https"),
        ("ftp://example.com", "scheme must be http or https"),
        ("https://example.com/path", "no path"),
        ("https://example.com/?q=1", "no path"),
        ("https://user@example.com", "user information"),
        ("https://example.com:notaport", "invalid port"),
    ]
    for raw, reason in cases:
        with pytest.raises(ValueError) as excinfo:
            main._parse_cors_allowed_origins(raw)
        message = str(excinfo.value)
        assert "CORS_ALLOWED_ORIGINS" in message and raw in message
        assert reason in message


def test_cors_demo_mode_methods_are_read_only() -> None:
    import main

    assert main._cors_allow_methods(True) == ["GET", "HEAD", "OPTIONS"]
    assert set(main._cors_allow_methods(False)) == {
        "GET",
        "POST",
        "PUT",
        "DELETE",
        "HEAD",
        "OPTIONS",
    }


# --- body limit and export rate limit ---------------------------------------


def test_request_body_limit_rejects_oversized_payload(client, monkeypatch) -> None:
    monkeypatch.setattr(body_limit, "MAX_REQUEST_BODY_BYTES", 64)

    response = client.post(
        "/auth/login", json={"username": "x" * 200, "password": "y"}
    )

    assert response.status_code == 413


def test_csv_export_is_rate_limited(admin, db, monkeypatch) -> None:
    monkeypatch.setattr(rate_limit, "EXPORT_MAX_PER_WINDOW", 2)

    for _ in range(2):
        response = admin.get("/data/export.csv")
        assert response.status_code == 200

    limited = admin.get("/data/export.csv")
    assert limited.status_code == 429


# --- pool revival -------------------------------------------------------------


class _FakeConn:
    closed = False

    def __init__(self, failures_before_success: int) -> None:
        self.failures_left = failures_before_success
        self.executed = []

    def execute(self, sql):
        self.executed.append(sql)
        if self.failures_left > 0:
            self.failures_left -= 1
            raise psycopg.OperationalError("connection reset")
        return None


class _FakePool:
    def __init__(self, conn) -> None:
        self.conn = conn
        self.checkouts = 0

    def connection(self):
        self.checkouts += 1

        @contextmanager
        def borrow():
            yield self.conn

        return borrow()


def test_connection_retries_transient_checkout_failure(monkeypatch) -> None:
    fake_conn = _FakeConn(failures_before_success=1)
    fake_pool = _FakePool(fake_conn)
    sleeps: list[float] = []
    monkeypatch.setattr(pool_module, "get_pool", lambda: fake_pool)
    monkeypatch.setattr(pool_module.time, "sleep", sleeps.append)

    with pool_module.connection() as conn:
        assert conn is fake_conn

    assert fake_pool.checkouts == 2
    assert len(sleeps) == 1


def test_worker_ingest_rejects_oversized_payloads(client, auth, db) -> None:
    # One hostname longer than any legal DNS name.
    too_long = client.post(
        "/worker/jobs/999999/results",
        headers=auth,
        json={
            "stages_ran": ["subdomains"],
            "subdomains": [{"hostname": "a" * 300 + ".example.com"}],
        },
    )
    assert too_long.status_code == 422

    # More entries than any real run produces (worker caps runs at 5,000).
    too_many = client.post(
        "/worker/jobs/999999/results",
        headers=auth,
        json={
            "stages_ran": ["subdomains"],
            "subdomains": [
                {"hostname": f"h{i}.example.com"} for i in range(10_001)
            ],
        },
    )
    assert too_many.status_code == 422


def test_login_and_program_payloads_are_length_capped(admin, anon_client) -> None:
    assert (
        anon_client.post(
            "/auth/login", json={"username": "admin", "password": "x" * 1001}
        ).status_code
        == 422
    )
    response = admin.post(
        "/programs",
        json={"name": "big", "scope": [f"d{i}.example.com" for i in range(101)]},
    )
    assert response.status_code == 422


def test_connection_does_not_retry_errors_from_the_caller(monkeypatch) -> None:
    fake_conn = _FakeConn(failures_before_success=0)
    fake_pool = _FakePool(fake_conn)
    monkeypatch.setattr(pool_module, "get_pool", lambda: fake_pool)
    monkeypatch.setattr(pool_module.time, "sleep", lambda _seconds: None)

    with pytest.raises(psycopg.OperationalError):
        with pool_module.connection():
            raise psycopg.OperationalError("query failed mid-request")

    assert fake_pool.checkouts == 1
