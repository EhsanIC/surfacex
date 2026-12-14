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
    assert body["program_name"] == "Acme"
    assert body["domain"] == "example.com"
    assert body["stages"] == ["subdomains"]
    assert body["status"] == "pending"
    assert body["created_at"]


def test_create_job_accepts_a_dns_stage(admin, db) -> None:
    program_id = make_program(admin)

    response = admin.post(
        "/jobs", json={"program_id": program_id, "stage": "dns"}
    )
    assert response.status_code == 201
    assert response.json()["stages"] == ["dns"]


def test_create_job_rejects_an_unsupported_stage(admin, db) -> None:
    program_id = make_program(admin)

    response = admin.post(
        "/jobs", json={"program_id": program_id, "stage": "nuclei"}
    )
    assert response.status_code == 422
    assert admin.get("/jobs").json() == []


def test_create_job_rejects_a_stage_the_program_disabled(admin, db) -> None:
    program_id = make_program(admin)
    db.execute(
        "UPDATE programs SET enabled_stages = '{subdomains}' WHERE id = %s",
        (program_id,),
    )

    response = admin.post(
        "/jobs", json={"program_id": program_id, "stage": "dns"}
    )
    assert response.status_code == 400
    assert "not enabled" in response.json()["detail"]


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


def test_create_job_rejects_invalid_domain(admin, db) -> None:
    program_id = make_program(admin)

    response = admin.post(
        "/jobs", json={"program_id": program_id, "domain": "garbage!!"}
    )
    assert response.status_code == 400
    assert response.json() == {"detail": "invalid domain"}
    assert admin.get("/jobs").json() == []


def test_create_job_rejects_a_duplicate_active_job(admin, db) -> None:
    program_id = make_program(admin)
    first = admin.post("/jobs", json={"program_id": program_id})
    assert first.status_code == 201

    duplicate = admin.post("/jobs", json={"program_id": program_id})
    assert duplicate.status_code == 409
    assert "already exists" in duplicate.json()["detail"]

    # Once the first job is finished, the domain may be queued again.
    db.execute(
        "UPDATE jobs SET status = 'done', finished_at = now() WHERE id = %s",
        (first.json()["id"],),
    )
    again = admin.post("/jobs", json={"program_id": program_id})
    assert again.status_code == 201


def test_create_discovery_and_dns_jobs_for_the_same_domain(admin, db) -> None:
    program_id = make_program(admin)

    discovery = admin.post(
        "/jobs", json={"program_id": program_id, "stage": "subdomains"}
    )
    assert discovery.status_code == 201

    dns = admin.post(
        "/jobs", json={"program_id": program_id, "stage": "dns"}
    )
    assert dns.status_code == 201
    assert dns.json()["stages"] == ["dns"]

    # A duplicate of either stage is still rejected.
    duplicate_discovery = admin.post(
        "/jobs", json={"program_id": program_id, "stage": "subdomains"}
    )
    duplicate_dns = admin.post(
        "/jobs", json={"program_id": program_id, "stage": "dns"}
    )
    assert duplicate_discovery.status_code == 409
    assert duplicate_dns.status_code == 409


def test_list_jobs_filters_and_paginates(admin, db) -> None:
    first_program = admin.post(
        "/programs",
        json={"name": "Acme", "scope": ["a.example.com", "b.example.com"]},
    ).json()["id"]
    second_program = admin.post(
        "/programs", json={"name": "Other", "scope": ["other.test"]}
    ).json()["id"]

    first_job = admin.post(
        "/jobs", json={"program_id": first_program, "domain": "a.example.com"}
    ).json()["id"]
    second_job = admin.post(
        "/jobs", json={"program_id": first_program, "domain": "b.example.com"}
    ).json()["id"]
    other_job = admin.post(
        "/jobs", json={"program_id": second_program}
    ).json()["id"]

    assert [job["id"] for job in admin.get("/jobs").json()] == [
        other_job,
        second_job,
        first_job,
    ]

    filtered = admin.get(f"/jobs?program_id={first_program}").json()
    assert [job["id"] for job in filtered] == [second_job, first_job]

    page = admin.get("/jobs?limit=1&offset=1").json()
    assert [job["id"] for job in page] == [second_job]

    assert admin.get("/jobs?limit=0").status_code == 422
    assert admin.get("/jobs?offset=-1").status_code == 422


def test_create_job_unknown_program(admin, db) -> None:
    response = admin.post("/jobs", json={"program_id": 999999})
    assert response.status_code == 404


def test_list_and_get_job(admin, db) -> None:
    program_id = make_program(admin)
    job_id = admin.post("/jobs", json={"program_id": program_id}).json()["id"]

    listing = admin.get("/jobs")
    assert listing.status_code == 200
    assert [job["id"] for job in listing.json()] == [job_id]
    assert listing.json()[0]["program_name"] == "Acme"

    detail = admin.get(f"/jobs/{job_id}")
    assert detail.status_code == 200
    assert detail.json()["id"] == job_id
    assert detail.json()["program_name"] == "Acme"
    assert detail.json()["found"] is None


def test_get_unknown_job(admin, db) -> None:
    response = admin.get("/jobs/999999")
    assert response.status_code == 404
    assert response.json() == {"detail": "job not found"}


def test_delete_a_pending_job(admin, db) -> None:
    program_id = make_program(admin)
    job_id = admin.post("/jobs", json={"program_id": program_id}).json()["id"]

    response = admin.delete(f"/jobs/{job_id}")
    assert response.status_code == 204
    assert response.content == b""
    assert admin.get(f"/jobs/{job_id}").status_code == 404
    assert admin.get("/jobs").json() == []

    # Deleting frees the active-job slot for the same domain and stage.
    again = admin.post("/jobs", json={"program_id": program_id})
    assert again.status_code == 201


def test_delete_rejects_a_running_job(admin, db) -> None:
    program_id = make_program(admin)
    job_id = admin.post("/jobs", json={"program_id": program_id}).json()["id"]
    db.execute(
        "UPDATE jobs SET status = 'running', started_at = now() WHERE id = %s",
        (job_id,),
    )

    response = admin.delete(f"/jobs/{job_id}")
    assert response.status_code == 409
    assert response.json() == {
        "detail": "only pending jobs can be removed (job is running)"
    }
    assert admin.get(f"/jobs/{job_id}").json()["status"] == "running"


def test_delete_rejects_a_finished_job(admin, db) -> None:
    program_id = make_program(admin)
    job_id = admin.post("/jobs", json={"program_id": program_id}).json()["id"]
    db.execute(
        "UPDATE jobs SET status = 'done', finished_at = now() WHERE id = %s",
        (job_id,),
    )

    response = admin.delete(f"/jobs/{job_id}")
    assert response.status_code == 409
    assert response.json() == {
        "detail": "only pending jobs can be removed (job is done)"
    }
    assert admin.get(f"/jobs/{job_id}").status_code == 200


def test_delete_rejects_an_unknown_job(admin, db) -> None:
    response = admin.delete("/jobs/999999")
    assert response.status_code == 404
    assert response.json() == {"detail": "job not found"}


def test_http_job_warns_when_nothing_has_resolved(admin, db) -> None:
    program_id = make_program(admin)

    response = admin.post(
        "/jobs", json={"program_id": program_id, "stage": "http"}
    )

    assert response.status_code == 201
    assert "run DNS first" in response.json()["warning"]


def test_http_job_has_no_warning_when_a_host_is_resolved(admin, db) -> None:
    program_id = make_program(admin)
    db.execute(
        "INSERT INTO subdomains "
        "(program_id, hostname, sources, resolved, last_resolved_at) "
        "VALUES (%s, %s, %s, true, now())",
        (program_id, "www.example.com", ["crtsh"]),
    )

    response = admin.post(
        "/jobs", json={"program_id": program_id, "stage": "http"}
    )

    assert response.status_code == 201
    assert response.json()["warning"] is None


# --- chained jobs ---------------------------------------------------------


def test_create_chained_job_splits_first_and_remaining(admin, db) -> None:
    program_id = make_program(admin)

    response = admin.post(
        "/jobs",
        json={
            "program_id": program_id,
            "stages": ["subdomains", "dns", "http"],
        },
    )

    assert response.status_code == 201
    body = response.json()
    assert body["stages"] == ["subdomains"]
    assert body["remaining_stages"] == ["dns", "http"]
    assert body["status"] == "pending"


def test_create_chained_job_dedupes_stages(admin, db) -> None:
    program_id = make_program(admin)

    response = admin.post(
        "/jobs",
        json={"program_id": program_id, "stages": ["dns", "dns", "http"]},
    )

    assert response.status_code == 201
    assert response.json()["stages"] == ["dns"]
    assert response.json()["remaining_stages"] == ["http"]


def test_create_chained_job_rejects_unknown_stage(admin, db) -> None:
    program_id = make_program(admin)

    response = admin.post(
        "/jobs",
        json={"program_id": program_id, "stages": ["subdomains", "nuclei"]},
    )

    assert response.status_code == 422
    assert admin.get("/jobs").json() == []


def test_create_chained_job_rejects_a_disabled_stage(admin, db) -> None:
    program_id = make_program(admin)
    db.execute(
        "UPDATE programs SET enabled_stages = '{subdomains}' WHERE id = %s",
        (program_id,),
    )

    response = admin.post(
        "/jobs",
        json={"program_id": program_id, "stages": ["subdomains", "dns"]},
    )

    assert response.status_code == 400
    assert "not enabled" in response.json()["detail"]
    assert admin.get("/jobs").json() == []


def test_create_chained_job_blocked_by_any_active_job(admin, db) -> None:
    program_id = make_program(admin)
    active = admin.post("/jobs", json={"program_id": program_id, "stage": "dns"})
    assert active.status_code == 201

    blocked = admin.post(
        "/jobs",
        json={
            "program_id": program_id,
            "stages": ["subdomains", "dns", "http"],
        },
    )
    assert blocked.status_code == 409
    assert blocked.json() == {"detail": "This domain already has an active job"}

    # Single-stage requests are unaffected by the block.
    single = admin.post(
        "/jobs", json={"program_id": program_id, "stage": "subdomains"}
    )
    assert single.status_code == 201


def test_create_job_rejects_both_stage_shapes(admin, db) -> None:
    program_id = make_program(admin)

    response = admin.post(
        "/jobs",
        json={"program_id": program_id, "stage": "dns", "stages": ["dns"]},
    )

    assert response.status_code == 422
    assert admin.get("/jobs").json() == []
