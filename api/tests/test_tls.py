"""TLS certificate grabbing (-tls-grab): storage, cert_changed, SAN hosts."""

import psycopg

FP1 = "aa" * 32
FP2 = "bb" * 32


def make_program(db, *, tls_enabled=True):
    row = db.execute(
        "INSERT INTO programs (name, scope, enabled_stages, tls_enabled) "
        "VALUES (%s, %s, %s, %s) RETURNING id",
        ("TLS Program", ["example.com"], ["http"], tls_enabled),
    ).fetchone()
    return row[0]


def make_job(db, program_id, *, status="running"):
    row = db.execute(
        "INSERT INTO jobs (program_id, domain, status, stages) "
        "VALUES (%s, 'example.com', %s, %s) RETURNING id",
        (program_id, status, ["http"]),
    ).fetchone()
    return row[0]


def seed_host(db, program_id, hostname="www.example.com"):
    db.execute(
        "INSERT INTO subdomains (program_id, hostname, sources, resolved, "
        "last_resolved_at) VALUES (%s, %s, %s, true, now())",
        (program_id, hostname, ["crtsh"]),
    )


def mark_baseline(db, program_id):
    db.execute(
        "INSERT INTO stage_baselines (program_id, domain, stage) "
        "VALUES (%s, 'example.com', 'http')",
        (program_id,),
    )


def seed_service(db, program_id, *, sans=(), subject=None, fingerprint=None):
    db.execute(
        "INSERT INTO http_services "
        "(program_id, hostname, port, scheme, url, status_code, title, tech, "
        " tls_subject_dn, tls_issuer_dn, tls_sans, tls_not_before, "
        " tls_not_after, tls_fingerprint_sha256) "
        "VALUES (%s, 'www.example.com', 443, 'https', "
        "        'https://www.example.com/', 200, 'Example', %s, %s, "
        "        'CN=Example CA', %s, '2026-01-01T00:00:00Z', "
        "        '2027-01-01T00:00:00Z', %s)",
        (program_id, ["nginx"], subject, list(sans), fingerprint),
    )


def tls_payload(*, sans=("www.example.com",), subject="CN=www.example.com",
                fingerprint=FP1, issuer="CN=Example CA", hostname="www.example.com"):
    return {
        "stages_ran": ["http"],
        "http": [
            {
                "hostname": hostname,
                "port": 443,
                "scheme": "https",
                "url": f"https://{hostname}/",
                "final_url": None,
                "status_code": 200,
                "title": "Example",
                "tech": ["nginx"],
                "headers": {},
                "favicon": None,
                "body_hash": None,
                "content_length": None,
                "tls": {
                    "subject_dn": subject,
                    "issuer_dn": issuer,
                    "sans": list(sans),
                    "not_before": "2026-01-01T00:00:00Z",
                    "not_after": "2027-06-01T00:00:00Z",
                    "fingerprint_sha256": fingerprint,
                    "self_signed": False,
                    "mismatched": False,
                },
            }
        ],
        "raw": {
            "http": {
                "status": "ok",
                "completed": True,
                "checked": 1,
                "checked_hostnames": [hostname],
                "ports": [80, 443],
            }
        },
    }


def post(client, auth, db, program_id, payload):
    job_id = make_job(db, program_id)
    response = client.post(
        f"/worker/jobs/{job_id}/results", headers=auth, json=payload
    )
    assert response.status_code == 200, response.text
    return response.json()


def kinds(db, program_id):
    return [
        row[0]
        for row in db.execute(
            "SELECT kind FROM changes WHERE program_id = %s ORDER BY id",
            (program_id,),
        ).fetchall()
    ]


def cert_row(db, program_id):
    return db.execute(
        "SELECT tls_subject_dn, tls_issuer_dn, tls_sans, "
        "tls_not_after, tls_fingerprint_sha256 "
        "FROM http_services WHERE program_id = %s",
        (program_id,),
    ).fetchone()


def test_cert_is_stored_on_baseline_run(client, auth, db) -> None:
    program_id = make_program(db)
    seed_host(db, program_id)

    post(client, auth, db, program_id, tls_payload(fingerprint=FP1.upper()))

    subject, issuer, sans, not_after, fingerprint = cert_row(db, program_id)
    assert subject == "CN=www.example.com"
    assert issuer == "CN=Example CA"
    assert sans == ["www.example.com"]
    assert not_after.year == 2027
    assert fingerprint == FP1  # normalized to lowercase
    assert kinds(db, program_id) == []  # baseline run is quiet


def test_renewal_same_names_emits_no_event(client, auth, db) -> None:
    program_id = make_program(db)
    seed_host(db, program_id)
    seed_service(db, program_id, sans=("www.example.com",),
                 subject="CN=www.example.com", fingerprint=FP1)
    mark_baseline(db, program_id)

    post(client, auth, db, program_id, tls_payload(fingerprint=FP2))

    assert kinds(db, program_id) == []
    assert cert_row(db, program_id)[4] == FP2  # stored fingerprint still updates


def test_san_change_emits_one_cert_changed(client, auth, db) -> None:
    program_id = make_program(db)
    seed_host(db, program_id)
    seed_service(db, program_id, sans=("www.example.com",),
                 subject="CN=www.example.com", fingerprint=FP1)
    mark_baseline(db, program_id)

    post(
        client, auth, db, program_id,
        tls_payload(sans=("www.example.com", "api.example.com"),
                    fingerprint=FP2),
    )

    assert kinds(db, program_id).count("cert_changed") == 1
    event = db.execute(
        "SELECT old_value, new_value FROM changes WHERE program_id = %s "
        "AND kind = 'cert_changed'",
        (program_id,),
    ).fetchone()
    assert event[0]["sans"] == ["www.example.com"]
    assert event[1]["sans"] == ["api.example.com", "www.example.com"]


def test_first_cert_fill_emits_no_event(client, auth, db) -> None:
    program_id = make_program(db)
    seed_host(db, program_id)
    seed_service(db, program_id)  # service exists, no cert recorded yet
    mark_baseline(db, program_id)

    post(client, auth, db, program_id, tls_payload())

    assert kinds(db, program_id) == []
    assert cert_row(db, program_id)[4] == FP1


def test_plain_response_keeps_stored_cert(client, auth, db) -> None:
    program_id = make_program(db)
    seed_host(db, program_id)
    seed_service(db, program_id, sans=("www.example.com",),
                 subject="CN=www.example.com", fingerprint=FP1)
    mark_baseline(db, program_id)
    payload = tls_payload()
    del payload["http"][0]["tls"]

    post(client, auth, db, program_id, payload)

    assert cert_row(db, program_id)[4] == FP1
    assert kinds(db, program_id) == []


def test_sans_become_tls_tagged_host_candidates(client, auth, db) -> None:
    program_id = make_program(db)
    seed_host(db, program_id)
    mark_baseline(db, program_id)

    post(
        client, auth, db, program_id,
        tls_payload(sans=("www.example.com", "api.example.com",
                          "*.example.com", "evil.com")),
    )

    hosts = dict(
        db.execute(
            "SELECT hostname, sources FROM subdomains WHERE program_id = %s",
            (program_id,),
        ).fetchall()
    )
    assert hosts["api.example.com"] == ["tls"]
    assert hosts["example.com"] == ["tls"]
    assert "evil.com" not in hosts
    assert set(hosts["www.example.com"]) == {"crtsh", "tls"}
    assert kinds(db, program_id).count("host_new") == 2


def test_tls_disabled_program_ignores_cert_data(client, auth, db) -> None:
    program_id = make_program(db, tls_enabled=False)
    seed_host(db, program_id)
    seed_service(db, program_id, sans=("www.example.com",),
                 subject="CN=www.example.com", fingerprint=FP1)
    mark_baseline(db, program_id)

    post(
        client, auth, db, program_id,
        tls_payload(sans=("api.example.com",), fingerprint=FP2),
    )

    assert cert_row(db, program_id)[4] == FP1
    assert db.execute(
        "SELECT count(*) FROM subdomains WHERE program_id = %s "
        "AND hostname = 'api.example.com'",
        (program_id,),
    ).fetchone()[0] == 0
    assert kinds(db, program_id) == []


def test_settings_partial_update_keeps_other_fields(admin, db) -> None:
    program_id = make_program(db, tls_enabled=True)
    db.execute(
        "UPDATE programs SET ports_authorized = true, "
        "port_profile = 'top1000' WHERE id = %s",
        (program_id,),
    )

    body = admin.put(
        f"/programs/{program_id}/settings", json={"tls_enabled": False}
    ).json()
    assert body["tls_enabled"] is False
    assert body["ports_authorized"] is True
    assert body["port_profile"] == "top1000"


def test_job_claim_carries_tls_enabled(client, auth, db) -> None:
    program_id = make_program(db, tls_enabled=False)
    make_job(db, program_id, status="pending")

    body = client.get("/worker/jobs/next", headers=auth).json()
    assert body["tls_enabled"] is False


def test_clean_http_entries_sanitizes_tls() -> None:
    from schemas.worker import HttpResultIn, TlsResultIn
    from services.http import clean_http_entries

    cleaned = clean_http_entries(
        [
            HttpResultIn(
                hostname="www.example.com",
                url="https://www.example.com/",
                tls=TlsResultIn(
                    subject_dn="CN=www.example.com",
                    sans=["WWW.Example.com", "*.example.com", "bad host",
                          "www.example.COM"],
                    not_before="not-a-date",
                    not_after="2027-01-01T00:00:00Z",
                    fingerprint_sha256="XYZ",
                ),
            )
        ]
    )

    tls = cleaned[("www.example.com", 443)].tls
    assert tls is not None
    assert tls.sans == ["www.example.com", "example.com"]
    assert tls.not_before is None
    assert tls.not_after is not None
    assert tls.fingerprint_sha256 is None
