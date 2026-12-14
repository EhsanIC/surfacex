"""Ports stage: eligibility, gates, ingest, baseline events, CDN rule."""

import psycopg


def make_program(db, *, authorized=True, profile="top100",
                 enabled=("subdomains", "dns", "ports", "http"),
                 scope=("example.com",)):
    row = db.execute(
        "INSERT INTO programs "
        "(name, scope, enabled_stages, ports_authorized, port_profile) "
        "VALUES (%s, %s, %s, %s, %s) RETURNING id",
        ("Ports Program", list(scope), list(enabled), authorized, profile),
    ).fetchone()
    return row[0]


def make_job(db, program_id, stage="ports", domain="example.com",
             status="running", remaining=()):
    row = db.execute(
        "INSERT INTO jobs (program_id, domain, status, stages, remaining_stages) "
        "VALUES (%s, %s, %s, %s, %s) RETURNING id",
        (program_id, domain, status, [stage], list(remaining)),
    ).fetchone()
    return row[0]


def seed_host(db, program_id, hostname="www.example.com", *, ips=("1.2.3.4",),
              resolved=True, first_seen_days_ago=0):
    db.execute(
        "INSERT INTO subdomains "
        "(program_id, hostname, sources, ips, resolved, last_resolved_at, "
        " first_seen, last_seen) "
        "VALUES (%s, %s, %s, %s, %s, CASE WHEN %s THEN now() END, "
        "        now() - make_interval(days => %s), now())",
        (program_id, hostname, ["crtsh"], list(ips), resolved, resolved,
         first_seen_days_ago),
    )


def mark_baseline(db, program_id, stage="ports", domain="example.com", days_ago=0):
    db.execute(
        "INSERT INTO stage_baselines (program_id, domain, stage, "
        "baseline_completed_at) "
        "VALUES (%s, %s, %s, now() - make_interval(days => %s))",
        (program_id, domain, stage, days_ago),
    )


def port_payload(entries, *, checked_ips, status="ok", completed=True,
                 cdn_ips=(), error=None):
    raw = {
        "status": status,
        "completed": completed,
        "checked_ips": list(checked_ips),
        "cdn_ips": list(cdn_ips),
    }
    if error:
        raw["error"] = error
    return {"stages_ran": ["ports"], "ports": entries, "raw": {"ports": raw}}


def entry(ip="1.2.3.4", port=443, *, is_cdn=False, protocol="tcp"):
    return {"ip": ip, "port": port, "protocol": protocol, "is_cdn": is_cdn}


def post(client, auth, db, program_id, payload, remaining=()):
    job_id = make_job(db, program_id, remaining=remaining)
    response = client.post(
        f"/worker/jobs/{job_id}/results", headers=auth, json=payload
    )
    assert response.status_code == 200, response.text
    return job_id, response.json()


def kinds(db, program_id):
    return [
        row[0]
        for row in db.execute(
            "SELECT kind FROM changes WHERE program_id = %s ORDER BY id",
            (program_id,),
        ).fetchall()
    ]


def open_ports(db, program_id):
    return db.execute(
        "SELECT ip, port, is_cdn FROM open_ports WHERE program_id = %s "
        "ORDER BY ip, port",
        (program_id,),
    ).fetchall()


# --- queue-time authorization gate -------------------------------------------

def test_queue_ports_requires_authorization(admin, db) -> None:
    unauthorized = make_program(db, authorized=False)
    resp = admin.post("/jobs", json={"program_id": unauthorized, "stage": "ports"})
    assert resp.status_code == 400
    assert "not authorized" in resp.json()["detail"]

    authorized = make_program(db, authorized=True)
    resp = admin.post("/jobs", json={"program_id": authorized, "stage": "ports"})
    assert resp.status_code == 201

    not_enabled = make_program(db, authorized=True, enabled=("subdomains", "dns"))
    resp = admin.post("/jobs", json={"program_id": not_enabled, "stage": "ports"})
    assert resp.status_code == 400
    assert "not enabled" in resp.json()["detail"]


def test_program_settings_endpoint(admin, db) -> None:
    program_id = make_program(db, authorized=False, profile="top100")

    resp = admin.put(
        f"/programs/{program_id}/settings",
        json={"ports_authorized": True, "port_profile": "top1000"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["ports_authorized"] is True
    assert body["port_profile"] == "top1000"
    # Authorizing syncs the stage switch on (no other enabled-stage editor).
    assert "ports" in body["enabled_stages"]

    resp = admin.put(
        f"/programs/{program_id}/settings",
        json={"ports_authorized": False, "port_profile": "top100"},
    )
    assert resp.json()["ports_authorized"] is False
    assert "ports" not in resp.json()["enabled_stages"]

    assert admin.put(
        "/programs/999999/settings",
        json={"ports_authorized": True, "port_profile": "top100"},
    ).status_code == 404


# --- /worker/jobs/{id}/ips eligibility ----------------------------------------

def test_ips_returns_unique_eligible_ips_once(client, auth, db) -> None:
    program_id = make_program(db)
    seed_host(db, program_id, "www.example.com", ips=("1.2.3.4",))
    seed_host(db, program_id, "api.example.com", ips=("1.2.3.4",))
    seed_host(db, program_id, "old.example.com", ips=("5.6.7.8",))
    seed_host(db, program_id, "dead.example.com", ips=("9.9.9.9",), resolved=False)
    # 5.6.7.8 was scanned today at the current profile: recency excludes it.
    db.execute(
        "INSERT INTO ip_port_checks (program_id, ip, profile) "
        "VALUES (%s, '5.6.7.8', 'top100')",
        (program_id,),
    )
    job_id = make_job(db, program_id)

    body = client.get(f"/worker/jobs/{job_id}/ips", headers=auth).json()
    assert body["ips"] == ["1.2.3.4"]
    assert body["profile"] == "top100"
    assert body["ports_authorized"] is True

    # Changing the profile makes the recently-checked IP eligible again.
    db.execute(
        "UPDATE programs SET port_profile = 'top1000' WHERE id = %s", (program_id,)
    )
    body = client.get(f"/worker/jobs/{job_id}/ips", headers=auth).json()
    assert body["ips"] == ["1.2.3.4", "5.6.7.8"]


def test_ips_empty_for_unauthorized_program(client, auth, db) -> None:
    program_id = make_program(db, authorized=False)
    seed_host(db, program_id)
    job_id = make_job(db, program_id)

    body = client.get(f"/worker/jobs/{job_id}/ips", headers=auth).json()
    assert body["ips"] == []
    assert body["ports_authorized"] is False


# --- ingest: baseline, events, identical rerun --------------------------------

def test_first_run_baselines_then_port_new_then_identical(client, auth, db) -> None:
    program_id = make_program(db)
    seed_host(db, program_id, first_seen_days_ago=7)

    # First completed run: quiet baseline, marker set, check recorded.
    _job, body = post(
        client, auth, db, program_id,
        port_payload([entry(port=443)], checked_ips=["1.2.3.4"]),
    )
    assert body["new"] == 1
    assert kinds(db, program_id) == []
    assert db.execute(
        "SELECT stage FROM stage_baselines WHERE program_id = %s AND stage = 'ports'",
        (program_id,),
    ).fetchall() == [("ports",)]
    assert db.execute(
        "SELECT ip, profile FROM ip_port_checks WHERE program_id = %s",
        (program_id,),
    ).fetchall() == [("1.2.3.4", "top100")]

    # A genuinely new port on an old host: one port_new event.
    post(
        client, auth, db, program_id,
        port_payload([entry(port=443), entry(port=8080)], checked_ips=["1.2.3.4"]),
    )
    assert kinds(db, program_id) == ["port_new"]
    event = db.execute(
        "SELECT entity_type, hostname, new_value FROM changes "
        "WHERE program_id = %s",
        (program_id,),
    ).fetchone()
    assert event[0] == "port"
    assert event[1] == "www.example.com"
    assert event[2] == {"ip": "1.2.3.4", "port": 8080, "protocol": "tcp"}

    # Identical rerun: zero new events.
    post(
        client, auth, db, program_id,
        port_payload([entry(port=443), entry(port=8080)], checked_ips=["1.2.3.4"]),
    )
    assert kinds(db, program_id) == ["port_new"]


def test_port_new_folds_for_host_created_since_last_ports_run(client, auth, db) -> None:
    program_id = make_program(db)
    # Domain baselined a week ago; this host only appeared today, so its
    # ports fold into host_new instead of emitting separate port_new events.
    mark_baseline(db, program_id, days_ago=7)
    seed_host(db, program_id, first_seen_days_ago=0)

    post(
        client, auth, db, program_id,
        port_payload([entry(port=443)], checked_ips=["1.2.3.4"]),
    )

    assert open_ports(db, program_id) == [("1.2.3.4", 443, False)]
    assert kinds(db, program_id) == []


def test_cdn_ip_only_stores_web_ports(client, auth, db) -> None:
    program_id = make_program(db)
    seed_host(db, program_id, first_seen_days_ago=7)
    mark_baseline(db, program_id, days_ago=7)

    _job, body = post(
        client, auth, db, program_id,
        port_payload(
            [entry(port=443, is_cdn=True), entry(port=8080, is_cdn=True)],
            checked_ips=["1.2.3.4"],
            cdn_ips=["1.2.3.4"],
        ),
    )

    assert open_ports(db, program_id) == [("1.2.3.4", 443, True)]
    assert body["ignored"] == 1
    assert db.execute(
        "SELECT is_cdn FROM ip_port_checks WHERE program_id = %s", (program_id,)
    ).fetchone() == (True,)


def test_ineligible_ip_results_are_dropped(client, auth, db) -> None:
    program_id = make_program(db)
    seed_host(db, program_id)

    _job, body = post(
        client, auth, db, program_id,
        port_payload(
            [entry(ip="9.9.9.9", port=443), entry(port=443)],
            checked_ips=["1.2.3.4", "9.9.9.9"],
        ),
    )

    assert open_ports(db, program_id) == [("1.2.3.4", 443, False)]
    assert body["ignored"] == 1
    assert body["checked"] == 1


def test_unauthorized_ingest_stores_nothing(client, auth, db) -> None:
    program_id = make_program(db, authorized=False)
    seed_host(db, program_id)

    job_id, _body = post(
        client, auth, db, program_id,
        port_payload([entry(port=443)], checked_ips=["1.2.3.4"]),
    )

    assert open_ports(db, program_id) == []
    error = db.execute(
        "SELECT error FROM jobs WHERE id = %s", (job_id,)
    ).fetchone()[0]
    assert "not authorized" in error


# --- blocked / failed runs and chaining ----------------------------------------

def test_blocked_run_names_gate_records_nothing_and_chain_continues(
    client, auth, db
) -> None:
    program_id = make_program(db)
    seed_host(db, program_id)

    job_id, body = post(
        client, auth, db, program_id,
        port_payload([], checked_ips=[], status="blocked", completed=False,
                     error="Ports stage is disabled on this worker "
                           "(PORTS_ENABLED=false)"),
        remaining=("http",),
    )

    assert body["status"] == "blocked"
    assert open_ports(db, program_id) == []
    assert db.execute(
        "SELECT count(*) FROM ip_port_checks WHERE program_id = %s", (program_id,)
    ).fetchone()[0] == 0
    error = db.execute(
        "SELECT error FROM jobs WHERE id = %s", (job_id,)
    ).fetchone()[0]
    assert "PORTS_ENABLED=false" in error
    # Chain continues: the HTTP follow-up job was queued.
    assert db.execute(
        "SELECT stages FROM jobs WHERE program_id = %s AND id <> %s",
        (program_id, job_id),
    ).fetchall() == [(["http"],)]


def test_tool_failure_records_nothing_and_stops_chain(client, auth, db) -> None:
    program_id = make_program(db)
    seed_host(db, program_id)

    job_id, _body = post(
        client, auth, db, program_id,
        port_payload([], checked_ips=[], status="error", completed=False,
                     error="naabu is not installed or not on PATH"),
        remaining=("http",),
    )

    assert open_ports(db, program_id) == []
    assert db.execute(
        "SELECT count(*) FROM stage_baselines WHERE program_id = %s "
        "AND stage = 'ports'",
        (program_id,),
    ).fetchone()[0] == 0
    assert db.execute(
        "SELECT count(*) FROM jobs WHERE program_id = %s AND id <> %s",
        (program_id, job_id),
    ).fetchone()[0] == 0


def test_zero_checked_run_does_not_consume_baseline(client, auth, db) -> None:
    program_id = make_program(db)
    seed_host(db, program_id)

    post(
        client, auth, db, program_id,
        port_payload([], checked_ips=[], status="ok", completed=True),
    )

    assert db.execute(
        "SELECT count(*) FROM stage_baselines WHERE program_id = %s "
        "AND stage = 'ports'",
        (program_id,),
    ).fetchone()[0] == 0


# --- dashboard reads -------------------------------------------------------------

def test_data_rows_include_ports_and_port_filter(admin, db) -> None:
    program_id = make_program(db)
    seed_host(db, program_id, first_seen_days_ago=7)
    db.execute(
        "INSERT INTO open_ports (program_id, ip, port, protocol) "
        "VALUES (%s, '1.2.3.4', 8443, 'tcp')",
        (program_id,),
    )

    rows = admin.get("/data?port=8443").json()
    assert [r["hostname"] for r in rows] == ["www.example.com"]
    assert rows[0]["ports"] == [
        {
            "ip": "1.2.3.4",
            "port": 8443,
            "protocol": "tcp",
            "is_cdn": False,
            "first_seen": rows[0]["ports"][0]["first_seen"],
            "last_seen": rows[0]["ports"][0]["last_seen"],
            "last_checked_at": rows[0]["ports"][0]["last_checked_at"],
        }
    ]
    assert admin.get("/data?port=9999").json() == []
