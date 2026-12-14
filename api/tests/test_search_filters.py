"""Phase 5 search syntax over /data, services mode, and program HTTP."""

import psycopg
from urllib.parse import quote


def make_program(db, name="Acme"):
    row = db.execute(
        "INSERT INTO programs (name, scope, enabled_stages) "
        "VALUES (%s, %s, %s) RETURNING id",
        (name, ["example.com"], ["subdomains", "dns", "http"]),
    ).fetchone()
    return row[0]


def add_host(db, program_id, hostname, *, ips=(), cname=None):
    db.execute(
        "INSERT INTO subdomains (program_id, hostname, sources, ips, cname, "
        "resolved, last_resolved_at) VALUES (%s,%s,%s,%s,%s,true,now()) "
        "ON CONFLICT (program_id, hostname) DO NOTHING",
        (program_id, hostname, ["crtsh"], list(ips), cname),
    )


def add_service(db, program_id, hostname, port=443, *, title="Example",
                tech=("nginx",), status=200):
    db.execute(
        "INSERT INTO http_services "
        "(program_id, hostname, port, scheme, url, status_code, title, tech) "
        "VALUES (%s,%s,%s,'https',%s,%s,%s,%s) "
        "ON CONFLICT (program_id, hostname, port) DO NOTHING",
        (program_id, hostname, port, f"https://{hostname}/", status, title,
         list(tech)),
    )


def add_open_port(db, program_id, ip, port, *, is_cdn=False, days_ago=0):
    db.execute(
        "INSERT INTO open_ports (program_id, ip, port, protocol, is_cdn, "
        "first_seen, last_seen, last_checked_at) "
        "VALUES (%s,%s,%s,'tcp',%s, now() - make_interval(days=>%s), now(), now()) "
        "ON CONFLICT (program_id, ip, port, protocol) DO NOTHING",
        (program_id, ip, port, is_cdn, days_ago),
    )


def add_change(db, program_id, hostname, *, kind="host_new", days_ago=0,
               acknowledged=False):
    db.execute(
        "INSERT INTO changes (program_id, domain, hostname, entity_type, "
        "kind, detected_at, acknowledged_at) "
        "VALUES (%s,'example.com',%s,'host',%s, "
        "now() - make_interval(days=>%s), CASE WHEN %s THEN now() END)",
        (program_id, hostname, kind, days_ago, acknowledged),
    )


def seed(db):
    """Two-program fixture covering every key's positive and negative side."""
    acme = make_program(db, "Acme")
    add_host(db, acme, "www.example.com", ips=("192.0.2.10",), cname="edge.cdn.net")
    add_host(db, acme, "api.example.com", ips=("192.0.2.11",))
    add_host(db, acme, "shop.other.test", ips=("192.0.2.12",))
    add_service(db, acme, "www.example.com", 443, title="Acme Login Page",
                tech=("WordPress", "PHP"), status=200)
    add_service(db, acme, "www.example.com", 80, title="Acme Login Page",
                tech=("WordPress",), status=301)
    add_service(db, acme, "api.example.com", 443, title="API",
                tech=("nginx",), status=503)
    add_service(db, acme, "shop.other.test", 443, title="Shop",
                tech=("Django",), status=200)
    add_open_port(db, acme, "192.0.2.10", 8443, is_cdn=True)
    add_open_port(db, acme, "192.0.2.11", 22)
    add_change(db, acme, "www.example.com", kind="host_new", days_ago=1)
    add_change(db, acme, "api.example.com", kind="ips_changed", days_ago=10)
    return acme


def hosts(admin, q):
    resp = admin.get(f"/data?q={quote(q, safe='')}")
    assert resp.status_code == 200, resp.text
    return [row["hostname"] for row in resp.json()]


def test_free_text_matches_service_title(admin, db) -> None:
    seed(db)
    assert hosts(admin, "login") == ["www.example.com"]


def test_each_key(admin, db) -> None:
    seed(db)
    assert hosts(admin, "tech:wordpress") == ["www.example.com"]
    assert hosts(admin, "tech:WORD") == ["www.example.com"]
    assert hosts(admin, "status:503") == ["api.example.com"]
    assert hosts(admin, 'title:"login page"') == ["www.example.com"]
    assert hosts(admin, "domain:api.example.com") == ["api.example.com"]
    assert hosts(admin, "cdn:true") == ["www.example.com"]
    assert set(hosts(admin, "cdn:false")) == {"api.example.com", "shop.other.test"}


def test_port_matches_http_or_open_port(admin, db) -> None:
    seed(db)
    # 8443 exists only as an open port; 80 only as an HTTP service.
    assert hosts(admin, "port:8443") == ["www.example.com"]
    assert hosts(admin, "port:80") == ["www.example.com"]
    assert hosts(admin, "port:22") == ["api.example.com"]
    assert hosts(admin, "port:9999") == []


def test_new_window_and_bare(admin, db) -> None:
    seed(db)
    assert hosts(admin, "new:") == ["api.example.com", "www.example.com"]
    assert hosts(admin, "new:7d") == ["www.example.com"]
    assert hosts(admin, "new:30d") == ["api.example.com", "www.example.com"]


def test_terms_and_together_and_counts_agree(admin, db) -> None:
    seed(db)
    assert hosts(admin, "tech:wordpress status:301") == ["www.example.com"]
    assert hosts(admin, "tech:wordpress status:503") == []

    counts = admin.get("/data/counts?q=tech%3Awordpress").json()
    assert counts["all"] == 1


def test_legacy_params_still_work_with_q(admin, db) -> None:
    acme = seed(db)
    rows = admin.get(
        f"/data?program_id={acme}&q={quote('tech:wordpress', safe='')}"
    ).json()
    assert [r["hostname"] for r in rows] == ["www.example.com"]
    legacy = admin.get("/data?new=true").json()
    assert {r["hostname"] for r in legacy} == {"www.example.com", "api.example.com"}


def test_invalid_q_is_a_friendly_400(admin, db) -> None:
    seed(db)
    resp = admin.get(f"/data?q={quote('bogus:thing', safe='')}")
    assert resp.status_code == 400
    assert "tech:wordpress" in resp.json()["detail"]

    resp = admin.get(f"/data?q={quote('finding:x', safe='')}")
    assert resp.status_code == 400
    assert "aren't collected yet" in resp.json()["detail"]


def test_services_mode_same_parser(admin, db) -> None:
    seed(db)
    resp = admin.get(f"/data/services?q={quote('tech:wordpress', safe='')}")
    assert resp.status_code == 200, resp.text
    rows = resp.json()
    assert {(r["hostname"], r["port"]) for r in rows} == {
        ("www.example.com", 443),
        ("www.example.com", 80),
    }
    assert rows[0]["program_name"] == "Acme"

    # port:8443 (open-port only) keeps that host's services in services mode.
    resp = admin.get(f"/data/services?q={quote('port:8443', safe='')}")
    assert {r["hostname"] for r in resp.json()} == {"www.example.com"}


def test_program_http_endpoint_accepts_q(admin, db) -> None:
    acme = seed(db)
    rows = admin.get(
        f"/programs/{acme}/http?q={quote('status:301', safe='')}"
    ).json()
    assert [(r["hostname"], r["port"]) for r in rows] == [("www.example.com", 80)]

    resp = admin.get(f"/programs/{acme}/http?q={quote('cdn:false', safe='')}")
    hosts_seen = {r["hostname"] for r in resp.json()}
    assert "www.example.com" not in hosts_seen

    bad = admin.get(f"/programs/{acme}/http?q={quote('port:nope', safe='')}")
    assert bad.status_code == 400


# --- CSV export ---------------------------------------------------------------

def test_export_services_csv_escapes_formula_cells(admin, db) -> None:
    import csv
    import io

    acme = seed(db)
    add_service(db, acme, "api.example.com", 8443, title="=SUM(A1:A2)",
                tech=("@evil",))

    resp = admin.get("/data/export.csv?format=services")
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/csv")
    assert "surfacex-services.csv" in resp.headers["content-disposition"]

    rows = list(csv.reader(io.StringIO(resp.text)))
    assert rows[0][:3] == ["hostname", "program_name", "port"]
    evil = [r for r in rows if r[2] == "8443"]
    assert evil and evil[0][5] == "'=SUM(A1:A2)"
    assert evil[0][6] == "'@evil"


def test_export_hosts_csv_respects_q(admin, db) -> None:
    import csv
    import io

    seed(db)
    resp = admin.get(f"/data/export.csv?q={quote('tech:wordpress', safe='')}")
    assert resp.status_code == 200
    assert "surfacex-hosts.csv" in resp.headers["content-disposition"]

    rows = list(csv.reader(io.StringIO(resp.text)))
    assert rows[0][0] == "hostname"
    assert [r[0] for r in rows[1:]] == ["www.example.com"]
    # The hosts row carries both sources: HTTP services and open ports.
    assert "8443" in rows[1][-1]


def test_export_row_cap_is_a_friendly_400(admin, db, monkeypatch) -> None:
    import routers.dashboard as dashboard_router

    seed(db)
    monkeypatch.setattr(dashboard_router, "EXPORT_MAX_ROWS", 1)

    resp = admin.get("/data/export.csv")
    assert resp.status_code == 400
    assert "too large" in resp.json()["detail"]


def test_export_invalid_q_is_a_friendly_400(admin, db) -> None:
    seed(db)
    resp = admin.get(f"/data/export.csv?q={quote('bogus:x', safe='')}")
    assert resp.status_code == 400
    assert "tech:wordpress" in resp.json()["detail"]
