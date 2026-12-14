"""Seed portfolio mockup data so every dashboard view has realistic content.

Six sample programs (well-known brand names used purely as mockup labels)
with hosts in every state the UI renders, HTTP services on 80/443 (redirects,
errors, stale/wildcard pages, TLS certs), finished subdomains/dns/ports/http
jobs, open ports, and change events. All IPs are RFC 5737 documentation
ranges and every hostname/title below is invented sample data — no real
scan output is involved.

Usage (from api/, after `python db/migrate.py`):

    python db/seed_mock.py

Reset to a clean slate (keeps the schema), then re-seed:

    TRUNCATE programs RESTART IDENTITY CASCADE;
"""

import hashlib
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import psycopg
from psycopg.types.json import Jsonb

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from db.settings import database_url

NOW = datetime.now(timezone.utc)


def hours_ago(hours: float) -> datetime:
    return NOW - timedelta(hours=hours)


def fake_hash(label: str) -> str:
    return hashlib.sha256(label.encode()).hexdigest()[:64]


def S(port=443, status=200, title="", tech=(), scheme=None, final=None,
      headers=None, clen=8000, **extra):
    """One HTTP service spec (httpx-style fields)."""
    spec = {
        "port": port,
        "scheme": scheme or ("http" if port == 80 else "https"),
        "status_code": status,
        "title": title,
        "tech": list(tech),
        "headers": headers
        or {"server": "nginx", "content-type": "text/html; charset=utf-8"},
        "content_length": clen,
    }
    if final:
        spec["final_url"] = final
    spec.update(extra)
    return spec


def H(hostname, ips=(), sources=("crtsh", "subfinder"), state="resolved",
      dns_h=5, resolved_h=5, first_days=20, services=(), extra_ports=(),
      cname=None):
    """One host spec. state: resolved | unresolved (NXDOMAIN) | unchecked."""
    return {
        "hostname": hostname,
        "sources": list(sources),
        "ips": list(ips) if state == "resolved" else [],
        "cname": cname,
        "resolved": state == "resolved",
        "dns_checked_hours_ago": None if state == "unchecked" else dns_h,
        "last_resolved_hours_ago": resolved_h if state == "resolved" else None,
        "first_seen_days_ago": first_days,
        "services": list(services),
        "extra_ports": list(extra_ports),
    }


def TLS(domain, sans=(), issuer="Let's Encrypt", self_signed=False):
    sans = [domain, *[s for s in sans if s != domain]]
    return {
        "subject_dn": f"CN={domain}",
        "issuer_dn": f"CN={issuer}",
        "sans": sans,
        "not_before": (NOW - timedelta(days=25)).isoformat(),
        "not_after": (NOW + timedelta(days=65)).isoformat(),
        "fingerprint_sha256": fake_hash(f"tls-cert:{domain}"),
        "self_signed": self_signed,
        "mismatched": False,
    }


def www_pair(domain, hostname, title, tech, ips, sans=(), issuer="Let's Encrypt"):
    """The common 80->443 sibling redirect + main HTTPS service."""
    return [
        S(80, 301, title, ["nginx"], final=f"https://{hostname}/",
          redirects_to_sibling=True, clen=162),
        S(443, 200, title, tech, changed=True, previous_title=title.split("—")[0].strip(),
          headers={"server": "nginx",
                   "content-type": "text/html; charset=utf-8",
                   "strict-transport-security": "max-age=31536000"},
          clen=15234, tls=TLS(hostname, sans, issuer)),
    ]


def brand_hosts(brand, domain, ip_base, *, shop_label="shop", support_label="support",
                extra_host=None, api_tech=("Express", "Node.js"), app_title=None):
    """The shared skeleton every sample program gets, minor variations aside."""

    def ip(n):
        return f"{ip_base}.{n}"

    hosts = [
        H(f"www.{domain}", [ip(10), ip(11)], ["crtsh", "subfinder", "wayback"],
          cname=f"edge.{domain}-cdn.example", first_days=45,
          extra_ports=[8443],
          services=www_pair(domain, f"www.{domain}", f"{brand} — Home",
                            ["nginx", "Next.js", "Cloudflare"], [ip(10)],
                            sans=[domain, f"m.{domain}"], issuer="DigiCert Inc")),
        H(domain, [ip(10), ip(11)], ["crtsh", "certspotter"], first_days=60,
          services=[S(443, 200, brand, ["nginx"],
                      tls=TLS(domain, [f"www.{domain}"], issuer="DigiCert Inc"))]),
        H(f"api.{domain}", [ip(12)], ["crtsh", "hackertarget"], first_days=38,
          services=[S(443, 200, f"{brand} API", list(api_tech),
                      headers={"content-type": "application/json"}, clen=128,
                      tls=TLS(f"api.{domain}"))]),
        H(f"app.{domain}", [ip(13)], ["subfinder", "anubis"], first_days=29,
          services=[S(443, 200, app_title or f"{brand} App",
                      ["Next.js", "React", "TypeScript"],
                      tls=TLS(f"app.{domain}"))]),
        H(f"account.{domain}", [ip(14)], ["crtsh", "wayback"], dns_h=26, resolved_h=26,
          first_days=22,
          services=[S(443, 302, "Sign in", ["Django", "Python"],
                      final=f"https://account.{domain}/login",
                      headers={"server": "gunicorn"}, clen=2048,
                      tls=TLS(f"account.{domain}", issuer="DigiCert Inc"))]),
        H(f"{support_label}.{domain}", [ip(15)], ["hackertarget", "certspotter"],
          first_days=31,
          services=[S(443, 200, f"{support_label.capitalize()} | {brand}",
                      ["Intercom", "React"], tls=TLS(f"{support_label}.{domain}"))]),
        H(f"{shop_label}.{domain}", [ip(16)], ["wayback", "anubis"], first_days=17,
          extra_ports=[8443],
          services=[S(443, 200, f"{brand} Store", ["Shopify", "Cloudflare"],
                      tls=TLS(f"{shop_label}.{domain}"))]),
        H(f"status.{domain}", [ip(17)], ["crtsh"], first_days=12,
          services=[S(443, 200, f"{brand} Status", ["Statuspage", "Astro"],
                      tls=TLS(f"status.{domain}"))]),
        H(f"careers.{domain}", [ip(18)], ["subfinder", "certspotter"], dns_h=72,
          resolved_h=72, first_days=25,
          services=[S(443, 200, f"Careers at {brand}", ["Greenhouse", "React"],
                      stale=True, failed_checks=3, last_failure_reason="timeout",
                      tls=TLS(f"careers.{domain}"))]),
        H(f"mail.{domain}", [ip(25)], ["crtsh"], dns_h=50, resolved_h=50,
          first_days=44, extra_ports=[25, 587]),
        H(f"assets.{domain}", [ip(19)], ["anubis"], cname=f"cdn.{domain}-cdn.example",
          first_days=15,
          services=[S(443, 200, "", [], wildcard=True, clen=890)]),
        H(f"legacy.{domain}", [], ["wayback", "subfinder"], state="unresolved",
          first_days=33),
        H(f"staging.{domain}", [], ["subfinder", "crtsh"], state="unchecked",
          first_days=2),
    ]
    if extra_host is not None:
        hosts.insert(1, extra_host)
    return hosts


MOCK_PROGRAMS = [
    {
        "name": "Ford Bug Bounty Program",
        "scope": ["ford.com"],
        "domain": "ford.com",
        "port_profile": "top100",
        "hosts": brand_hosts(
            "Ford", "ford.com", "192.0.2",
            shop_label="shop", support_label="support",
            api_tech=("Kong", "Java"),
            extra_host=H("owner.ford.com", ["192.0.2.20"], ["crtsh", "wayback"],
                         first_days=9, dns_h=9, resolved_h=9,
                         services=[S(443, 200, "Ford Owner", ["React", "Node.js"],
                                     tls=TLS("owner.ford.com"))]),
        ),
    },
    {
        "name": "Tesla",
        "scope": ["tesla.com"],
        "domain": "tesla.com",
        "port_profile": "top1000",
        "hosts": brand_hosts(
            "Tesla", "tesla.com", "198.51.100",
            shop_label="shop", support_label="service",
            api_tech=("Go", "gRPC"),
            extra_host=H("ir.tesla.com", ["198.51.100.20"], ["crtsh"],
                         first_days=7, dns_h=7, resolved_h=7,
                         services=[S(443, 404, "Not Found", ["nginx"], clen=153)]),
        ),
    },
    {
        "name": "SoundCloud",
        "scope": ["soundcloud.com"],
        "domain": "soundcloud.com",
        "port_profile": "top100",
        "hosts": brand_hosts(
            "SoundCloud", "soundcloud.com", "203.0.113",
            shop_label="premium", support_label="help",
            api_tech=("Rails", "Ruby"),
            app_title="SoundCloud — Hear the world's sounds",
            extra_host=H("m.soundcloud.com", ["203.0.113.20"], ["crtsh", "anubis"],
                         first_days=6, dns_h=6, resolved_h=6,
                         services=[S(443, 302, "SoundCloud",
                                     final="https://m.soundcloud.com/",
                                     tls=TLS("m.soundcloud.com"))]),
        ),
    },
    {
        "name": "Netflix",
        "scope": ["netflix.com"],
        "domain": "netflix.com",
        "port_profile": "top100",
        "hosts": brand_hosts(
            "Netflix", "netflix.com", "192.0.2",
            shop_label="devices", support_label="help",
            api_tech=("Java", "Spring Boot"),
            extra_host=H("press.netflix.com", ["192.0.2.120"], ["certspotter"],
                         first_days=8, dns_h=8, resolved_h=8,
                         services=[S(443, 200, "Netflix Press", ["WordPress", "PHP"],
                                     tls=TLS("press.netflix.com"))]),
        ),
    },
    {
        "name": "Proton VPN",
        "scope": ["protonvpn.com"],
        "domain": "protonvpn.com",
        "port_profile": "top1000",
        "hosts": brand_hosts(
            "Proton VPN", "protonvpn.com", "198.51.100",
            shop_label="download", support_label="support",
            api_tech=("Go", "PostgreSQL"),
            extra_host=H("nl-01.protonvpn.com", ["198.51.100.120"], ["crtsh"],
                         first_days=5, dns_h=5, resolved_h=5,
                         extra_ports=[1194, 51820],
                         services=[S(443, 200, "Proton VPN — Netherlands #1",
                                     ["nginx"], tls=TLS("nl-01.protonvpn.com"))]),
        ),
    },
    {
        "name": "Spotify",
        "scope": ["spotify.com"],
        "domain": "spotify.com",
        "port_profile": "top100",
        "hosts": brand_hosts(
            "Spotify", "spotify.com", "203.0.113",
            shop_label="premium", support_label="support",
            api_tech=("Python", "Flask"),
            app_title="Spotify — Web Player",
            extra_host=H("open.spotify.com", ["203.0.113.120"], ["crtsh", "wayback"],
                         first_days=8, dns_h=8, resolved_h=8,
                         services=[S(443, 200, "Spotify — Web Player",
                                     ["React", "Webpack"],
                                     tls=TLS("open.spotify.com"))]),
        ),
    },
]


def upsert_program(cur, program: dict) -> int:
    cur.execute("SELECT id FROM programs WHERE name = %s", (program["name"],))
    row = cur.fetchone()
    stages = ["subdomains", "dns", "ports", "http"]
    values = (
        program["scope"],
        stages,
        True,
        program.get("port_profile", "top100"),
        True,
    )
    if row:
        cur.execute(
            """
            UPDATE programs
            SET scope = %s, enabled_stages = %s, ports_authorized = %s,
                port_profile = %s, tls_enabled = %s
            WHERE id = %s
            """,
            (*values, row[0]),
        )
        return row[0]
    cur.execute(
        """
        INSERT INTO programs
            (name, scope, enabled_stages, ports_authorized, port_profile, tls_enabled)
        VALUES (%s, %s, %s, %s, %s, %s)
        RETURNING id
        """,
        (program["name"], *values),
    )
    return cur.fetchone()[0]


def _port_entries(hosts):
    """{(ip, port): is_cdn} the ports stage would report for these specs."""
    entries: dict[tuple[str, int], bool] = {}
    for host in hosts:
        is_cdn = bool(host.get("cname") and "cdn" in host["cname"])
        for ip in host["ips"]:
            for service in host["services"]:
                entries[(ip, service["port"])] = is_cdn
            for port in host["extra_ports"]:
                entries[(ip, port)] = is_cdn
    return entries


def seed_jobs(cur, program_id: int, domain: str, hosts: list[dict], offset_h: int):
    """Insert one finished job per stage; return ({stage: id}, {stage: finished})."""
    resolved = [h for h in hosts if h["resolved"]]
    checked_dns = [h for h in hosts if h["dns_checked_hours_ago"] is not None]
    entries = _port_entries(hosts)
    service_hosts = {h["hostname"] for h in hosts if h["services"]}
    service_count = sum(len(h["services"]) for h in hosts)
    unique_ips = {ip for h in hosts for ip in h["ips"]}

    specs = [
        ("subdomains", 24 * 9 + offset_h,
         {"found": len(hosts) + 6, "new": 3, "updated": len(hosts) - 3, "dropped": 2}),
        ("dns", 48 + offset_h // 2,
         {"checked": len(checked_dns), "newly_resolved": 2, "no_longer_resolving": 1}),
        ("ports", 26 + offset_h // 3,
         {"found": len(entries), "new": 5, "updated": max(0, len(entries) - 5),
          "dropped": 0, "checked": len(unique_ips),
          "responded": len({ip for ip, _port in entries})}),
        ("http", 5 + offset_h // 6,
         {"found": service_count, "new": 4,
          "updated": max(0, service_count - 4), "dropped": 2,
          "checked": len(resolved), "responded": len(service_hosts)}),
    ]

    job_ids: dict[str, int] = {}
    finished_at: dict[str, datetime] = {}
    for stage, finished_h, counts in specs:
        cur.execute(
            """
            SELECT id, finished_at FROM jobs
            WHERE program_id = %s AND domain = %s AND status = 'done'
              AND %s = ANY(stages)
            ORDER BY finished_at DESC
            LIMIT 1
            """,
            (program_id, domain, stage),
        )
        row = cur.fetchone()
        if row:
            job_ids[stage] = row[0]
            finished_at[stage] = row[1]
            continue
        finished = hours_ago(finished_h)
        started = finished - timedelta(minutes=4)
        cur.execute(
            """
            INSERT INTO jobs
                (program_id, domain, stages, status, started_at, finished_at,
                 found, new, updated, dropped,
                 newly_resolved, no_longer_resolving, checked, responded)
            VALUES (%s, %s, %s, 'done', %s, %s,
                    %s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING id
            """,
            (
                program_id, domain, [stage], started, finished,
                counts.get("found"), counts.get("new"), counts.get("updated"),
                counts.get("dropped"), counts.get("newly_resolved"),
                counts.get("no_longer_resolving"), counts.get("checked"),
                counts.get("responded"),
            ),
        )
        job_ids[stage] = cur.fetchone()[0]
        finished_at[stage] = finished

    for stage, finished in finished_at.items():
        cur.execute(
            """
            INSERT INTO stage_baselines (program_id, domain, stage, baseline_completed_at)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (program_id, domain, stage) DO NOTHING
            """,
            (program_id, domain, stage, finished),
        )
    return job_ids, finished_at


def upsert_host(cur, program_id: int, job_ids: dict[str, int], host: dict) -> int:
    checked = host["dns_checked_hours_ago"]
    resolved = host["last_resolved_hours_ago"]
    cur.execute(
        """
        INSERT INTO subdomains
            (program_id, hostname, sources, ips, cname, resolved,
             dns_checked_at, last_resolved_at, first_seen, last_seen,
             first_seen_job_id)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (program_id, hostname) DO UPDATE SET
            sources = EXCLUDED.sources,
            ips = EXCLUDED.ips,
            cname = EXCLUDED.cname,
            resolved = EXCLUDED.resolved,
            dns_checked_at = EXCLUDED.dns_checked_at,
            last_resolved_at = EXCLUDED.last_resolved_at,
            first_seen = LEAST(subdomains.first_seen, EXCLUDED.first_seen),
            last_seen = EXCLUDED.last_seen,
            first_seen_job_id = COALESCE(
                subdomains.first_seen_job_id, EXCLUDED.first_seen_job_id)
        RETURNING id
        """,
        (
            program_id,
            host["hostname"],
            host["sources"],
            host["ips"],
            host["cname"],
            host["resolved"],
            hours_ago(checked) if checked is not None else None,
            hours_ago(resolved) if resolved is not None else None,
            NOW - timedelta(days=host["first_seen_days_ago"]),
            hours_ago(checked or 24),
            job_ids.get("subdomains"),
        ),
    )
    return cur.fetchone()[0]


def upsert_service(cur, program_id, job_ids, hostname, service) -> int:
    scheme = service["scheme"]
    url = f"{scheme}://{hostname}/"
    label = f"{hostname}:{service['port']}"
    tls = service.get("tls") or {}
    cur.execute(
        """
        INSERT INTO http_services
            (program_id, hostname, port, scheme, url, final_url, status_code,
             title, tech, headers, favicon, body_hash, content_length,
             signature, wildcard, stale, failed_checks,
             redirects_to_sibling, last_failure_reason, changed,
             previous_title, first_seen, last_seen, last_checked_at,
             last_job_id, first_seen_job_id,
             tls_subject_dn, tls_issuer_dn, tls_sans, tls_not_before,
             tls_not_after, tls_fingerprint_sha256, tls_self_signed, tls_mismatched)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (program_id, hostname, port) DO UPDATE SET
            scheme = EXCLUDED.scheme,
            url = EXCLUDED.url,
            final_url = EXCLUDED.final_url,
            status_code = EXCLUDED.status_code,
            title = EXCLUDED.title,
            tech = EXCLUDED.tech,
            headers = EXCLUDED.headers,
            favicon = EXCLUDED.favicon,
            body_hash = EXCLUDED.body_hash,
            content_length = EXCLUDED.content_length,
            signature = EXCLUDED.signature,
            wildcard = EXCLUDED.wildcard,
            stale = EXCLUDED.stale,
            failed_checks = EXCLUDED.failed_checks,
            redirects_to_sibling = EXCLUDED.redirects_to_sibling,
            last_failure_reason = EXCLUDED.last_failure_reason,
            changed = EXCLUDED.changed,
            previous_title = EXCLUDED.previous_title,
            last_seen = EXCLUDED.last_seen,
            last_checked_at = EXCLUDED.last_checked_at,
            last_job_id = EXCLUDED.last_job_id,
            tls_subject_dn = EXCLUDED.tls_subject_dn,
            tls_issuer_dn = EXCLUDED.tls_issuer_dn,
            tls_sans = EXCLUDED.tls_sans,
            tls_not_before = EXCLUDED.tls_not_before,
            tls_not_after = EXCLUDED.tls_not_after,
            tls_fingerprint_sha256 = EXCLUDED.tls_fingerprint_sha256,
            tls_self_signed = EXCLUDED.tls_self_signed,
            tls_mismatched = EXCLUDED.tls_mismatched
        RETURNING id
        """,
        (
            program_id,
            hostname,
            service["port"],
            scheme,
            url,
            service.get("final_url") or url,
            service.get("status_code"),
            service.get("title"),
            service.get("tech") or [],
            Jsonb(service.get("headers") or {}),
            fake_hash(f"favicon:{label}")[:32],
            fake_hash(f"body:{label}")[:32],
            service.get("content_length"),
            fake_hash(f"signature:{label}")[:32],
            service.get("wildcard", False),
            service.get("stale", False),
            service.get("failed_checks", 0),
            service.get("redirects_to_sibling", False),
            service.get("last_failure_reason"),
            service.get("changed", False),
            service.get("previous_title"),
            NOW - timedelta(days=14),
            hours_ago(5),
            hours_ago(5),
            job_ids.get("http"),
            job_ids.get("http"),
            tls.get("subject_dn"),
            tls.get("issuer_dn"),
            tls.get("sans") or [],
            tls.get("not_before"),
            tls.get("not_after"),
            tls.get("fingerprint_sha256"),
            tls.get("self_signed", False),
            tls.get("mismatched", False),
        ),
    )
    return cur.fetchone()[0]


def seed_ports(cur, program_id, program, hosts, job_ids):
    """open_ports + ip_port_checks rows; returns ({(ip, port): id}, {ip: hostname})."""
    entries = _port_entries(hosts)
    ip_owner: dict[str, str] = {}
    for host in hosts:
        for ip in host["ips"]:
            ip_owner.setdefault(ip, host["hostname"])

    port_ids: dict[tuple[str, int], int] = {}
    cdn_by_ip: dict[str, bool] = {}
    for (ip, port), is_cdn in sorted(entries.items()):
        cdn_by_ip[ip] = cdn_by_ip.get(ip, False) or is_cdn
        cur.execute(
            """
            INSERT INTO open_ports
                (program_id, ip, port, protocol, is_cdn,
                 first_seen, last_seen, last_checked_at,
                 first_seen_job_id, last_job_id)
            VALUES (%s, %s, %s, 'tcp', %s, %s, %s, %s, %s, %s)
            ON CONFLICT (program_id, ip, port, protocol) DO UPDATE SET
                is_cdn = EXCLUDED.is_cdn,
                last_seen = EXCLUDED.last_seen,
                last_checked_at = EXCLUDED.last_checked_at,
                last_job_id = EXCLUDED.last_job_id
            RETURNING id
            """,
            (
                program_id, ip, port, is_cdn,
                NOW - timedelta(days=18), hours_ago(26), hours_ago(26),
                job_ids.get("ports"), job_ids.get("ports"),
            ),
        )
        port_ids[(ip, port)] = cur.fetchone()[0]

    for ip in sorted(ip_owner):
        cur.execute(
            """
            INSERT INTO ip_port_checks (program_id, ip, last_checked_at, is_cdn, profile)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (program_id, ip) DO UPDATE SET
                last_checked_at = EXCLUDED.last_checked_at,
                is_cdn = EXCLUDED.is_cdn,
                profile = EXCLUDED.profile
            """,
            (
                program_id, ip, hours_ago(26), cdn_by_ip.get(ip, False),
                program.get("port_profile", "top100"),
            ),
        )
    return port_ids, ip_owner


def record_change(cur, program_id, domain, hostname, entity_type, entity_id,
                  kind, old_value, new_value, detected_hours_ago, ack=False):
    cur.execute(
        """
        INSERT INTO changes
            (program_id, domain, hostname, entity_type, entity_id, kind,
             old_value, new_value, detected_at, acknowledged_at)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            program_id, domain, hostname, entity_type, entity_id, kind,
            Jsonb(old_value) if old_value is not None else None,
            Jsonb(new_value) if new_value is not None else None,
            hours_ago(detected_hours_ago),
            hours_ago(max(0, detected_hours_ago - 2)) if ack else None,
        ),
    )


def seed_changes(cur, program_id, program, host_ids, service_ids, service_specs,
                 port_ids, ip_owner):
    # Events are append-only by nature; seed them once per program so
    # re-running the whole seed stays idempotent like the upserts above.
    cur.execute("SELECT 1 FROM changes WHERE program_id = %s LIMIT 1", (program_id,))
    if cur.fetchone():
        return
    domain = program["domain"]
    hosts = program["hosts"]
    by_name = {h["hostname"]: h for h in hosts}

    # Recent first-seen hosts: host_new (keeps the "New changes" filter alive).
    newest = sorted(hosts, key=lambda h: h["first_seen_days_ago"])[:2]
    for host in newest:
        record_change(
            cur, program_id, domain, host["hostname"], "host", host_ids[host["hostname"]],
            "host_new", None,
            {"hostname": host["hostname"], "sources": host["sources"]},
            host["first_seen_days_ago"] * 24, ack=host["first_seen_days_ago"] > 5,
        )

    api_host = f"api.{domain}"
    if api_host in by_name:
        record_change(cur, program_id, domain, api_host, "host", host_ids[api_host],
                      "host_became_resolved", {"resolved": False},
                      {"resolved": True, "ips": by_name[api_host]["ips"]}, 100, ack=True)
    legacy = f"legacy.{domain}"
    if legacy in by_name:
        record_change(cur, program_id, domain, legacy, "host", host_ids[legacy],
                      "host_became_unresolved", {"resolved": True},
                      {"resolved": False}, 50)

    www = f"www.{domain}"
    if www in by_name:
        record_change(cur, program_id, domain, www, "host", host_ids[www],
                      "ips_changed", {"ips": by_name[www]["ips"][:-1]},
                      {"ips": by_name[www]["ips"]}, 30)
        www_svc = service_specs.get((www, 443), {})
        record_change(cur, program_id, domain, www, "service",
                      service_ids[(www, 443)], "service_new", None,
                      {"port": 443, "status_code": www_svc.get("status_code"),
                       "title": www_svc.get("title"), "tech": www_svc.get("tech") or []},
                      26)
        if www_svc.get("previous_title"):
            record_change(cur, program_id, domain, www, "service",
                          service_ids[(www, 443)], "service_title_changed",
                          {"title": www_svc["previous_title"]},
                          {"title": www_svc.get("title")}, 8)
        tls = www_svc.get("tls") or {}
        if tls:
            record_change(cur, program_id, domain, www, "service",
                          service_ids[(www, 443)], "cert_changed",
                          {"subject_dn": f"CN={domain}", "sans": [domain],
                           "fingerprint_sha256": fake_hash(f"tls-old:{www}")[:64]},
                          {"subject_dn": tls.get("subject_dn"), "sans": tls.get("sans"),
                           "fingerprint_sha256": tls.get("fingerprint_sha256")}, 15)

    app_host = f"app.{domain}"
    if (app_host, 443) in service_specs:
        spec = service_specs[(app_host, 443)]
        record_change(cur, program_id, domain, app_host, "service",
                      service_ids[(app_host, 443)], "service_tech_changed",
                      {"tech": ["React"]}, {"tech": spec.get("tech") or []}, 70, ack=True)

    shop_host = next(
        (
            h["hostname"]
            for h in hosts
            if (h["hostname"], 443) in service_specs
            and h["hostname"].split(".")[0]
            in ("shop", "premium", "devices", "download")
        ),
        None,
    )
    if shop_host:
        spec = service_specs[(shop_host, 443)]
        record_change(cur, program_id, domain, shop_host, "service",
                      service_ids[(shop_host, 443)], "service_status_changed",
                      {"status_code": 200},
                      {"status_code": spec.get("status_code")}, 12)

    extra_ports = [(ip, port) for (ip, port) in sorted(port_ids) if port not in (80, 443)]
    if extra_ports:
        ip, port = extra_ports[0]
        record_change(cur, program_id, domain, ip_owner.get(ip, ip), "port",
                      port_ids[(ip, port)], "port_new", None,
                      {"ip": ip, "port": port, "protocol": "tcp"}, 20)


def main() -> None:
    with psycopg.connect(database_url()) as conn:
        with conn.cursor() as cur:
            for index, program in enumerate(MOCK_PROGRAMS):
                program_id = upsert_program(cur, program)
                job_ids, _finished = seed_jobs(
                    cur, program_id, program["domain"], program["hosts"],
                    offset_h=index * 11,
                )
                host_ids: dict[str, int] = {}
                service_ids: dict[tuple[str, int], int] = {}
                service_specs: dict[tuple[str, int], dict] = {}
                for host in program["hosts"]:
                    host_ids[host["hostname"]] = upsert_host(
                        cur, program_id, job_ids, host
                    )
                    for service in host["services"]:
                        key = (host["hostname"], service["port"])
                        service_ids[key] = upsert_service(
                            cur, program_id, job_ids, host["hostname"], service
                        )
                        service_specs[key] = service
                port_ids, ip_owner = seed_ports(
                    cur, program_id, program, program["hosts"], job_ids
                )
                seed_changes(
                    cur, program_id, program, host_ids, service_ids,
                    service_specs, port_ids, ip_owner,
                )
                print(
                    f"{program['name']}: id={program_id}, "
                    f"{len(host_ids)} hosts, {len(service_ids)} services, "
                    f"{len(port_ids)} open ports seeded"
                )

    print(
        "done. Reset with: TRUNCATE programs RESTART IDENTITY CASCADE; "
        "then re-run this seed."
    )


if __name__ == "__main__":
    main()
