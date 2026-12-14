"""Integration tests for the cross-program data inventory endpoint."""

import psycopg


def make_program(
    db: psycopg.Connection, name: str = "Program", scope: list[str] | None = None
) -> int:
    row = db.execute(
        "INSERT INTO programs (name, scope) VALUES (%s, %s) RETURNING id",
        (name, scope or ["example.com"]),
    ).fetchone()
    return row[0]


def add_subdomain(
    db: psycopg.Connection,
    program_id: int,
    hostname: str,
    *,
    resolved: bool = True,
    checked: bool = True,
    ips: list[str] | None = None,
    cname: str | None = None,
) -> None:
    db.execute(
        """
        INSERT INTO subdomains
            (program_id, hostname, sources, ips, cname, resolved,
             dns_checked_at, last_resolved_at)
        VALUES (%s, %s, %s, %s, %s, %s,
                CASE WHEN %s THEN now() END,
                CASE WHEN %s THEN now() END)
        """,
        (
            program_id,
            hostname,
            ["crtsh"],
            ips or [],
            cname,
            resolved,
            checked,
            resolved,
        ),
    )


def add_service(
    db: psycopg.Connection,
    program_id: int,
    hostname: str,
    port: int,
    *,
    scheme: str = "https",
    status_code: int = 200,
    title: str = "Example",
    tech: list[str] | None = None,
    stale: bool = False,
) -> None:
    db.execute(
        """
        INSERT INTO http_services
            (program_id, hostname, port, scheme, url, status_code, title,
             tech, stale)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            program_id,
            hostname,
            port,
            scheme,
            f"{scheme}://{hostname}/",
            status_code,
            title,
            tech or ["nginx"],
            stale,
        ),
    )


def test_data_returns_one_row_per_subdomain_with_all_services(db, admin):
    program_id = make_program(db, "Acme")
    add_subdomain(
        db, program_id, "www.example.com", ips=["192.0.2.1"], cname="cdn.example.net"
    )
    add_subdomain(db, program_id, "api.example.com")
    add_service(db, program_id, "www.example.com", 80, scheme="http", status_code=301)
    add_service(db, program_id, "www.example.com", 443, title="Acme")

    response = admin.get("/data")
    assert response.status_code == 200, response.text
    rows = response.json()

    assert [row["hostname"] for row in rows] == [
        "api.example.com",
        "www.example.com",
    ]

    www = rows[1]
    assert www["program_id"] == program_id
    assert www["program_name"] == "Acme"
    assert www["resolved"] is True
    assert www["ips"] == ["192.0.2.1"]
    assert www["cname"] == "cdn.example.net"
    for service in www["http"]:
        assert service.pop("last_checked_at")
    assert www["http"] == [
        {
            "port": 80,
            "scheme": "http",
            "url": "http://www.example.com/",
            "final_url": None,
            "status_code": 301,
            "title": "Example",
            "tech": ["nginx"],
            "wildcard": False,
            "stale": False,
            "headers": {},
            "favicon": None,
            "content_length": None,
            "redirects_to_sibling": False,
            "changed": False,
            "is_new": False,
            "tls_subject_dn": None,
            "tls_issuer_dn": None,
            "tls_sans": [],
            "tls_not_before": None,
            "tls_not_after": None,
            "tls_fingerprint_sha256": None,
            "tls_self_signed": False,
            "tls_mismatched": False,
        },
        {
            "port": 443,
            "scheme": "https",
            "url": "https://www.example.com/",
            "final_url": None,
            "status_code": 200,
            "title": "Acme",
            "tech": ["nginx"],
            "wildcard": False,
            "stale": False,
            "headers": {},
            "favicon": None,
            "content_length": None,
            "redirects_to_sibling": False,
            "changed": False,
            "is_new": False,
            "tls_subject_dn": None,
            "tls_issuer_dn": None,
            "tls_sans": [],
            "tls_not_before": None,
            "tls_not_after": None,
            "tls_fingerprint_sha256": None,
            "tls_self_signed": False,
            "tls_mismatched": False,
        },
    ]

    assert rows[0]["http"] == []


def test_data_filters_by_program_search_and_http_presence(db, admin):
    acme = make_program(db, "Acme")
    beta = make_program(db, "Beta")
    add_subdomain(db, acme, "www.acme.test")
    add_subdomain(db, beta, "api.beta.test")
    add_service(db, beta, "api.beta.test", 443)

    by_program = admin.get(f"/data?program_id={acme}").json()
    assert [row["hostname"] for row in by_program] == ["www.acme.test"]

    by_search = admin.get("/data?search=beta").json()
    assert [row["hostname"] for row in by_search] == ["api.beta.test"]

    with_http = admin.get("/data?has_http=true").json()
    assert [row["hostname"] for row in with_http] == ["api.beta.test"]

    without_http = admin.get("/data?has_http=false").json()
    assert [row["hostname"] for row in without_http] == ["www.acme.test"]


def test_data_filters_resolved_and_paginates(db, admin):
    program_id = make_program(db)
    add_subdomain(db, program_id, "a.example.com", resolved=True)
    add_subdomain(db, program_id, "b.example.com", resolved=False)
    add_subdomain(db, program_id, "c.example.com", resolved=True)

    unresolved = admin.get("/data?resolved=false").json()
    assert [row["hostname"] for row in unresolved] == ["b.example.com"]

    first = admin.get("/data?limit=1&offset=0").json()
    second = admin.get("/data?limit=1&offset=1").json()
    assert [row["hostname"] for row in first] == ["a.example.com"]
    assert [row["hostname"] for row in second] == ["b.example.com"]


def test_data_view_filter_and_counts(db, admin):
    program_id = make_program(db)
    add_subdomain(db, program_id, "live.example.com")
    add_service(db, program_id, "live.example.com", 443)
    add_subdomain(
        db, program_id, "pending.example.com", resolved=False, checked=False
    )
    add_subdomain(db, program_id, "mail.example.com")
    add_subdomain(db, program_id, "dead.example.com", resolved=False)
    # Answered once, but stale now: not live web anymore.
    add_subdomain(db, program_id, "stale.example.com")
    add_service(db, program_id, "stale.example.com", 443, stale=True)

    live = admin.get("/data?view=live").json()
    assert [row["hostname"] for row in live] == ["live.example.com"]

    pending = admin.get("/data?view=pending").json()
    assert [row["hostname"] for row in pending] == ["pending.example.com"]

    everything = admin.get("/data?view=all").json()
    assert len(everything) == 5

    counts = admin.get("/data/counts").json()
    assert counts == {"all": 5, "live": 1, "pending": 1}

    scoped = admin.get("/data/counts?search=pending").json()
    assert scoped == {"all": 1, "live": 0, "pending": 1}


def test_data_filter_by_id(db, admin):
    program_id = make_program(db)
    add_subdomain(db, program_id, "one.example.com")
    add_subdomain(db, program_id, "two.example.com")
    target_id = db.execute(
        "SELECT id FROM subdomains WHERE hostname = 'two.example.com'"
    ).fetchone()[0]

    rows = admin.get(f"/data?id={target_id}").json()
    assert [row["hostname"] for row in rows] == ["two.example.com"]
