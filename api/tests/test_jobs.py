"""Dashboard job endpoints."""


def make_program(admin) -> int:
    response = admin.post(
        "/programs", json={"name": "Acme", "scope": ["example.com"]}
    )
    assert response.status_code == 201
    return response.json()["id"]


def test_create_job_defaults_domain_and_stages(admin, db) -> None:
    program_id = make_program(admin)

    response = admin.post("/jobs", json={"program_id": program_id})
    assert response.status_code == 201
    body = response.json()
    assert body["program_id"] == program_id
    assert body["domain"] == "example.com"
    assert body["stages"] == ["subdomains"]
    assert body["status"] == "pending"
    assert body["created_at"]


def test_create_job_accepts_in_scope_domain(admin, db) -> None:
    program_id = make_program(admin)

    response = admin.post(
        "/jobs", json={"program_id": program_id, "domain": "API.Example.com."}
    )
    assert response.status_code == 201
    assert response.json()["domain"] == "api.example.com"


def test_create_job_rejects_out_of_scope_domain(admin, db) -> None:
    program_id = make_program(admin)

    response = admin.post(
        "/jobs", json={"program_id": program_id, "domain": "evil.com"}
    )
    assert response.status_code == 400
    assert response.json() == {
        "detail": "domain is not in the program scope"
    }


def test_create_job_unknown_program(admin, db) -> None:
    response = admin.post("/jobs", json={"program_id": 999999})
    assert response.status_code == 404


def test_list_and_get_job(admin, db) -> None:
    program_id = make_program(admin)
    job_id = admin.post("/jobs", json={"program_id": program_id}).json()["id"]

    listing = admin.get("/jobs")
    assert listing.status_code == 200
    assert [job["id"] for job in listing.json()] == [job_id]

    detail = admin.get(f"/jobs/{job_id}")
    assert detail.status_code == 200
    assert detail.json()["id"] == job_id
    assert detail.json()["found"] is None


def test_get_unknown_job(admin, db) -> None:
    response = admin.get("/jobs/999999")
    assert response.status_code == 404
    assert response.json() == {"detail": "job not found"}
