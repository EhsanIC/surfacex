"""Phase 2 change tracking: acceptance tests from the Technical Roadmap Guide.

The two headline guarantees: a second identical run creates zero events, and
a title change needs two consecutive runs before it creates an event.
"""

from pathlib import Path

import psycopg

MIGRATIONS = Path(__file__).resolve().parent.parent / "db" / "migrations"


def make_program(db, scope=("example.com",)):
    row = db.execute(
        "INSERT INTO programs (name, scope, enabled_stages) "
        "VALUES (%s, %s, %s) RETURNING id",
        ("Change Program", list(scope), ["subdomains", "dns", "http"]),
    ).fetchone()
    return row[0]


def make_job(db, program_id, stage, domain="example.com"):
    row = db.execute(
        "INSERT INTO jobs (program_id, domain, status, stages) "
        "VALUES (%s, %s, 'running', %s) RETURNING id",
        (program_id, domain, [stage]),
    ).fetchone()
    return row[0]


def mark_baseline(db, program_id, stage, domain="example.com"):
    db.execute(
        "INSERT INTO stage_baselines (program_id, domain, stage) VALUES (%s, %s, %s)",
        (program_id, domain, stage),
    )


def seed_host(db, program_id, hostname="www.example.com", *, ips=(), cname=None,
              resolved=False, dns_checked=False):
    db.execute(
        "INSERT INTO subdomains "
        "(program_id, hostname, sources, ips, cname, resolved, "
        " last_resolved_at, dns_checked_at) "
        "VALUES (%s, %s, %s, %s, %s, %s, "
        "        CASE WHEN %s THEN now() END, CASE WHEN %s THEN now() END)",
        (program_id, hostname, ["crtsh"], list(ips), cname, resolved,
         resolved, dns_checked),
    )


def post(client, auth, db, program_id, stage, payload, domain="example.com"):
    job_id = make_job(db, program_id, stage, domain)
    response = client.post(
        f"/worker/jobs/{job_id}/results", headers=auth, json=payload
    )
    assert response.status_code == 200, response.text
    return response.json()


def changes(db, program_id):
    return db.execute(
        "SELECT kind, hostname, old_value, new_value FROM changes "
        "WHERE program_id = %s ORDER BY id",
        (program_id,),
    ).fetchall()


def kinds(db, program_id):
    return [row[0] for row in changes(db, program_id)]


def http_payload(title="Example", tech=("nginx",), status_code=200, port=443):
    return {
        "stages_ran": ["http"],
        "http": [
            {
                "hostname": "www.example.com",
                "port": port,
                "scheme": "https",
                "url": "https://www.example.com/",
                "final_url": None,
                "status_code": status_code,
                "title": title,
                "tech": list(tech),
                "headers": {"server": "nginx"},
                "favicon": "123",
                "body_hash": None,
                "content_length": None,
            }
        ],
        "raw": {
            "http": {
                "status": "ok",
                "completed": True,
                "checked": 1,
                "checked_hostnames": ["www.example.com"],
                "ports": [80, 443],
            }
        },
    }


def dns_entry(hostname="www.example.com", status="resolved", ips=("1.2.3.4",),
              cname=None):
    return {
        "hostname": hostname,
        "resolved": status == "resolved",
        "dns_status": status,
        "ips": list(ips),
        "cname": cname,
    }


def dns_payload(*entries):
    return {"stages_ran": ["dns"], "dns": list(entries)}


# --- Headline acceptance test 1: identical rerun creates zero events --------

def test_second_identical_run_creates_zero_events(client, auth, db) -> None:
    program_id = make_program(db)
    seed_host(db, program_id, ips=("1.2.3.4",), resolved=True, dns_checked=True)
    for stage in ("subdomains", "dns", "http"):
        mark_baseline(db, program_id, stage)

    # First run stores the service (and emits its service_new); clear the
    # log so the assertion below is purely about identical reruns.
    post(client, auth, db, program_id, "http", http_payload())
    db.execute("DELETE FROM changes WHERE program_id = %s", (program_id,))

    for _ in range(2):
        post(client, auth, db, program_id, "dns", dns_payload(dns_entry()))
        post(client, auth, db, program_id, "http", http_payload())
        post(
            client, auth, db, program_id, "subdomains",
            {"subdomains": [{"hostname": "www.example.com", "sources": ["crtsh"]}]},
        )

    assert changes(db, program_id) == []


# --- Headline acceptance test 2: title debounce needs two consecutive runs --

def test_title_change_needs_two_consecutive_runs(client, auth, db) -> None:
    program_id = make_program(db)
    seed_host(db, program_id, resolved=True)
    mark_baseline(db, program_id, "http")

    post(client, auth, db, program_id, "http", http_payload(title="Old title"))
    db.execute("DELETE FROM changes WHERE program_id = %s", (program_id,))

    # First run with the new title: pends only, no event, stored title kept.
    post(client, auth, db, program_id, "http", http_payload(title="New title"))
    assert kinds(db, program_id) == []
    title, pending = db.execute(
        "SELECT title, pending_title FROM http_services WHERE program_id = %s",
        (program_id,),
    ).fetchone()
    assert (title, pending) == ("Old title", "New title")

    # Second consecutive run with the same new title: exactly one event.
    post(client, auth, db, program_id, "http", http_payload(title="New title"))
    assert kinds(db, program_id) == ["service_title_changed"]
    row = changes(db, program_id)[0]
    assert row[2] == {"title": "Old title"}
    assert row[3] == {"title": "New title"}
    title, pending = db.execute(
        "SELECT title, pending_title FROM http_services WHERE program_id = %s",
        (program_id,),
    ).fetchone()
    assert (title, pending) == ("New title", None)

    # Third identical run: nothing more.
    post(client, auth, db, program_id, "http", http_payload(title="New title"))
    assert kinds(db, program_id) == ["service_title_changed"]


def test_title_flapping_back_clears_pending_without_event(client, auth, db) -> None:
    program_id = make_program(db)
    seed_host(db, program_id, resolved=True)
    mark_baseline(db, program_id, "http")
    post(client, auth, db, program_id, "http", http_payload(title="Stable"))
    db.execute("DELETE FROM changes WHERE program_id = %s", (program_id,))

    post(client, auth, db, program_id, "http", http_payload(title="Challlenge"))
    post(client, auth, db, program_id, "http", http_payload(title="Stable"))

    assert kinds(db, program_id) == []
    pending = db.execute(
        "SELECT pending_title FROM http_services WHERE program_id = %s",
        (program_id,),
    ).fetchone()[0]
    assert pending is None


def test_tech_change_is_debounced_and_order_insensitive(client, auth, db) -> None:
    program_id = make_program(db)
    seed_host(db, program_id, resolved=True)
    mark_baseline(db, program_id, "http")
    post(client, auth, db, program_id, "http",
         http_payload(title="T", tech=("nginx", "php")))
    db.execute("DELETE FROM changes WHERE program_id = %s", (program_id,))

    # Same tech in a different order is not a change at all.
    post(client, auth, db, program_id, "http",
         http_payload(title="T", tech=("php", "nginx")))
    assert kinds(db, program_id) == []

    post(client, auth, db, program_id, "http",
         http_payload(title="T", tech=("apache", "php", "nginx")))
    assert kinds(db, program_id) == []
    post(client, auth, db, program_id, "http",
         http_payload(title="T", tech=("nginx", "apache", "php")))
    assert kinds(db, program_id) == ["service_tech_changed"]


def test_status_change_emits_immediately(client, auth, db) -> None:
    program_id = make_program(db)
    seed_host(db, program_id, resolved=True)
    mark_baseline(db, program_id, "http")
    post(client, auth, db, program_id, "http", http_payload(status_code=200))
    db.execute("DELETE FROM changes WHERE program_id = %s", (program_id,))

    post(client, auth, db, program_id, "http", http_payload(status_code=503))
    assert kinds(db, program_id) == ["service_status_changed"]


# --- DNS rules ---------------------------------------------------------------

def test_dns_error_keeps_state_and_emits_nothing(client, auth, db) -> None:
    program_id = make_program(db)
    seed_host(db, program_id, ips=("1.2.3.4",), resolved=True, dns_checked=True)
    mark_baseline(db, program_id, "dns")

    post(client, auth, db, program_id, "dns",
         dns_payload(dns_entry(status="error", ips=())))

    assert kinds(db, program_id) == []
    row = db.execute(
        "SELECT resolved, ips FROM subdomains WHERE program_id = %s",
        (program_id,),
    ).fetchone()
    assert row == (True, ["1.2.3.4"])


def test_nxdomain_flips_once_and_keeps_old_ips(client, auth, db) -> None:
    program_id = make_program(db)
    seed_host(db, program_id, ips=("1.2.3.4",), resolved=True, dns_checked=True)
    mark_baseline(db, program_id, "dns")

    post(client, auth, db, program_id, "dns",
         dns_payload(dns_entry(status="nxdomain", ips=())))
    post(client, auth, db, program_id, "dns",
         dns_payload(dns_entry(status="nxdomain", ips=())))

    assert kinds(db, program_id) == ["host_became_unresolved"]
    row = db.execute(
        "SELECT resolved, ips FROM subdomains WHERE program_id = %s",
        (program_id,),
    ).fetchone()
    assert row == (False, ["1.2.3.4"])


def test_became_resolved_folds_ip_change_into_one_event(client, auth, db) -> None:
    program_id = make_program(db)
    seed_host(db, program_id)
    mark_baseline(db, program_id, "dns")

    post(client, auth, db, program_id, "dns", dns_payload(dns_entry()))

    assert kinds(db, program_id) == ["host_became_resolved"]


def test_ips_and_cname_changes(client, auth, db) -> None:
    program_id = make_program(db)
    seed_host(db, program_id, ips=("1.2.3.4", "5.6.7.8"), resolved=True,
              dns_checked=True)
    mark_baseline(db, program_id, "dns")

    # Reordered IPs only: no event.
    post(client, auth, db, program_id, "dns",
         dns_payload(dns_entry(ips=("5.6.7.8", "1.2.3.4"))))
    assert kinds(db, program_id) == []

    post(client, auth, db, program_id, "dns",
         dns_payload(dns_entry(ips=("1.2.3.4",))))
    assert kinds(db, program_id) == ["ips_changed"]

    post(client, auth, db, program_id, "dns",
         dns_payload(dns_entry(ips=("1.2.3.4",), cname="example.com")))
    assert kinds(db, program_id) == ["ips_changed", "cname_changed"]


# --- Baseline ----------------------------------------------------------------

def test_first_completed_run_is_a_quiet_baseline(client, auth, db) -> None:
    program_id = make_program(db)

    # No marker: first discovery run stores silently and sets the marker.
    post(client, auth, db, program_id, "subdomains",
         {"subdomains": [{"hostname": "www.example.com", "sources": ["crtsh"]}]})
    assert kinds(db, program_id) == []
    markers = db.execute(
        "SELECT stage FROM stage_baselines WHERE program_id = %s", (program_id,)
    ).fetchall()
    assert markers == [("subdomains",)]

    # The next new host is a real event now.
    post(client, auth, db, program_id, "subdomains",
         {"subdomains": [{"hostname": "api.example.com", "sources": ["crtsh"]}]})
    assert kinds(db, program_id) == ["host_new"]


def test_failed_and_zero_checked_runs_do_not_set_baseline(client, auth, db) -> None:
    program_id = make_program(db)
    seed_host(db, program_id, resolved=True)

    post(client, auth, db, program_id, "dns",
         {"dns": [], "raw": {"dns": {"status": "error", "error": "dnsx boom"}}})
    post(client, auth, db, program_id, "http",
         {"stages_ran": ["http"], "http": [],
          "raw": {"http": {"status": "ok", "completed": True, "checked": 0}}})

    markers = db.execute(
        "SELECT stage FROM stage_baselines WHERE program_id = %s", (program_id,)
    ).fetchall()
    assert markers == []


def test_backfill_marks_only_stages_with_data(db) -> None:
    program_id = make_program(db, scope=("example.com", "empty.org"))
    seed_host(db, program_id, ips=("1.2.3.4",), resolved=True, dns_checked=True)
    db.execute(
        "INSERT INTO http_services (program_id, hostname, port, scheme, url) "
        "VALUES (%s, 'www.example.com', 443, 'https', 'https://www.example.com/')",
        (program_id,),
    )

    sql = (MIGRATIONS / "0012_change_tracking.sql").read_text(encoding="utf-8")
    with db.cursor() as cur:
        for statement in sql.split(";\n"):
            if statement.strip():
                cur.execute(statement)

    markers = set(
        db.execute(
            "SELECT domain, stage FROM stage_baselines WHERE program_id = %s",
            (program_id,),
        ).fetchall()
    )
    assert markers == {
        ("example.com", "subdomains"),
        ("example.com", "dns"),
        ("example.com", "http"),
    }


# --- Folding -------------------------------------------------------------------

def test_new_host_folds_child_events(client, auth, db) -> None:
    program_id = make_program(db)
    mark_baseline(db, program_id, "subdomains")
    mark_baseline(db, program_id, "dns")
    mark_baseline(db, program_id, "http")

    post(client, auth, db, program_id, "subdomains",
         {"subdomains": [{"hostname": "www.example.com", "sources": ["crtsh"]}]})
    assert kinds(db, program_id) == ["host_new"]

    # A host created by the DNS ingest itself emits no DNS child event.
    post(client, auth, db, program_id, "dns",
         dns_payload(dns_entry(hostname="made-up.example.com")))
    assert kinds(db, program_id) == ["host_new"]


def test_service_new_on_existing_host(client, auth, db) -> None:
    program_id = make_program(db)
    seed_host(db, program_id, resolved=True)
    mark_baseline(db, program_id, "http")

    post(client, auth, db, program_id, "http", http_payload(port=443))
    assert kinds(db, program_id) == ["service_new"]

    post(client, auth, db, program_id, "http", http_payload(port=80))
    # port=80 payload still says https scheme in the helper URL; the service
    # identity is host+port, so this is a second new service.
    assert kinds(db, program_id) == ["service_new", "service_new"]


# --- Events API --------------------------------------------------------------

def seed_change(db, program_id, kind="host_new", hostname="www.example.com",
                domain="example.com", days_ago=0, acknowledged=False):
    row = db.execute(
        "INSERT INTO changes "
        "(program_id, domain, hostname, entity_type, kind, old_value, new_value, "
        " detected_at, acknowledged_at) "
        "VALUES (%s, %s, %s, 'host', %s, NULL, %s::jsonb, "
        "        now() - make_interval(days => %s), "
        "        CASE WHEN %s THEN now() END) RETURNING id",
        (program_id, domain, hostname, kind, '{"hostname": "x"}', days_ago,
         acknowledged),
    ).fetchone()
    return row[0]


def test_changes_list_filters_and_cursor(client, admin, db) -> None:
    program_id = make_program(db)
    seed_change(db, program_id, kind="host_new", days_ago=3)
    seed_change(db, program_id, kind="service_new", hostname="api.example.com",
                days_ago=2)
    seed_change(db, program_id, kind="ips_changed", days_ago=1)
    seed_change(db, program_id, kind="host_new", days_ago=0, acknowledged=True)

    page1 = admin.get(f"/programs/{program_id}/changes?limit=2").json()
    assert [i["kind"] for i in page1["items"]] == ["host_new", "ips_changed"]
    assert page1["next_cursor"]

    from urllib.parse import quote

    page2 = admin.get(
        f"/programs/{program_id}/changes?limit=2&cursor={quote(page1['next_cursor'], safe='')}"
    ).json()
    assert [i["kind"] for i in page2["items"]] == ["service_new", "host_new"]
    assert page2["next_cursor"] is None
    ids = [i["id"] for i in page1["items"] + page2["items"]]
    assert len(set(ids)) == 4

    only_new = admin.get(
        f"/programs/{program_id}/changes?acknowledged=false&kind=host_new"
    ).json()
    assert len(only_new["items"]) == 1

    by_host = admin.get(
        f"/programs/{program_id}/changes?hostname=api.example.com"
    ).json()
    assert [i["kind"] for i in by_host["items"]] == ["service_new"]


def test_changes_list_rejects_bad_kind_and_cursor(admin, db) -> None:
    program_id = make_program(db)
    assert admin.get(
        f"/programs/{program_id}/changes?kind=bogus"
    ).status_code == 400
    assert admin.get(
        f"/programs/{program_id}/changes?cursor=not-a-cursor"
    ).status_code == 400
    assert admin.get("/programs/999999/changes").status_code == 404


def test_changes_counts_group_unacknowledged_last_7_days(admin, db) -> None:
    program_id = make_program(db)
    seed_change(db, program_id, kind="host_new", days_ago=1)
    seed_change(db, program_id, kind="host_new", days_ago=2)
    seed_change(db, program_id, kind="service_new", days_ago=1)
    seed_change(db, program_id, kind="ips_changed", days_ago=1, acknowledged=True)
    seed_change(db, program_id, kind="host_new", days_ago=30)

    body = admin.get(f"/programs/{program_id}/changes/counts").json()
    assert body["total"] == 3
    assert body["by_kind"]["host_new"] == 2
    assert body["by_kind"]["service_new"] == 1
    assert body["by_kind"]["ips_changed"] == 0


def test_changes_acknowledge_ids_and_all(admin, db) -> None:
    program_id = make_program(db)
    first = seed_change(db, program_id, kind="host_new")
    second = seed_change(db, program_id, kind="ips_changed")
    seed_change(db, program_id, kind="service_new", domain="other.org")

    resp = admin.post(
        f"/programs/{program_id}/changes/acknowledge", json={"ids": [first]}
    )
    assert resp.json() == {"acknowledged": 1}

    resp = admin.post(
        f"/programs/{program_id}/changes/acknowledge",
        json={"domain": "example.com"},
    )
    assert resp.json() == {"acknowledged": 1}

    remaining = admin.get(f"/programs/{program_id}/changes?acknowledged=false").json()
    assert [i["id"] for i in remaining["items"]] != [first, second]
    assert len(remaining["items"]) == 1

    resp = admin.post(
        f"/programs/{program_id}/changes/acknowledge", json={}
    )
    assert resp.json() == {"acknowledged": 1}
    assert admin.post(
        "/programs/999999/changes/acknowledge", json={}
    ).status_code == 404


def test_changes_retention_drops_old_events(admin, db) -> None:
    program_id = make_program(db)
    seed_change(db, program_id, kind="host_new", days_ago=100)
    fresh = seed_change(db, program_id, kind="host_new", days_ago=0)

    body = admin.get(f"/programs/{program_id}/changes").json()
    assert [i["id"] for i in body["items"]] == [fresh]


def test_changes_endpoints_require_admin(anon_client, auth, db) -> None:
    program_id = make_program(db)
    assert anon_client.get(f"/programs/{program_id}/changes").status_code == 401
    # The worker token does not satisfy the admin router either.
    assert anon_client.get(
        f"/programs/{program_id}/changes", headers=auth
    ).status_code == 401


def test_data_new_filter_and_unacked_flag(admin, db) -> None:
    program_id = make_program(db)
    seed_host(db, program_id, resolved=True)
    seed_change(db, program_id, kind="host_new")

    rows = admin.get("/data?new=true").json()
    assert [r["hostname"] for r in rows] == ["www.example.com"]
    assert rows[0]["has_unacked_changes"] is True

    admin.post(f"/programs/{program_id}/changes/acknowledge", json={})
    assert admin.get("/data?new=true").json() == []
    rows = admin.get("/data").json()
    assert rows[0]["has_unacked_changes"] is False
