"""Dashboard is public; worker routes still require the shared token."""

def test_login_endpoint_is_removed(anon_client, db) -> None:
    response = anon_client.post(
        "/auth/login",
        json={"username": "admin", "password": "anything"},
    )
    assert response.status_code == 404


def test_health_reports_request_timing(anon_client) -> None:
    response = anon_client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert float(response.headers["x-process-time-ms"]) >= 0


def test_dashboard_routes_are_public(anon_client, db) -> None:
    assert anon_client.get("/programs").status_code == 200
    assert anon_client.get("/jobs").status_code == 200
    assert anon_client.get("/data").status_code == 200
    assert anon_client.get("/data/counts").status_code == 200
    assert anon_client.get("/programs/1/subdomains").status_code == 404


def test_worker_routes_still_require_worker_token(anon_client, auth, db) -> None:
    assert anon_client.get("/worker/jobs/next").status_code == 401
    assert anon_client.get("/worker/jobs/next", headers=auth).status_code == 204
