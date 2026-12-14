# SurfaceX

**A low-risk attack surface scanner for authorized security programs.**

SurfaceX discovers and tracks the external footprint of a target: subdomains, DNS records, live web services, open ports, and known vulnerabilities. It is built around safety by default. Scans stay inside a defined scope, run slowly, and touch the target as little as possible.

> **Status:** in active development. The core architecture is defined and the first version is being built.

## Why SurfaceX

Most recon tooling is a pile of fast, noisy scripts. SurfaceX is meant to be the opposite: a small, controlled system that keeps results organized over time and respects the limits of each program.

- **Scope first.** Every result is checked against the program's scope. Nothing outside it is stored or scanned.
- **Low impact.** Active stages use low request rates, short timeouts, and a minimal port list (80 and 443 by default).
- **Opt-in stages.** Passive stages run by default. HTTP probing, port checks, and vulnerability checks are turned on deliberately, per program.
- **Change tracking.** See what is new since the last scan, not just a long list of everything.
- **Auditable.** Every scan records who started it, on what target, with which stages, and when.

## Features

| Stage | What it does | Touches the target |
| --- | --- | --- |
| Subdomains | Passive discovery with subdomain.center, Anubis, HackerTarget, Cert Spotter, Wayback, subfinder, crt.sh, and optional Chaos/VirusTotal | No, third-party sources only |
| DNS | Resolves A/AAAA/CNAME with `dnsx` as a separate queued job | DNS servers only |
| HTTP probing | Status, title, technology, TLS certificate (-tls-grab) | Yes, rate limited |
| Ports | `naabu` connect scan of unique resolved IPs at a per-program profile (top-100 most common ports by default; top-1000 or full range by explicit choice); CDN IPs only ever record 80/443 | Yes — opt-in twice over: per-program authorization plus the worker's `PORTS_ENABLED` |
| Vulnerabilities | Nuclei with safe templates | Yes, opt-in, flagged for manual review |

The original Guard pipeline was passive subdomain enumeration, DNS resolution
with `shuffledns` + `dnsx`, an HTTP probe on port 443 with `httpx`, and Nuclei
against the stored URLs. It did not scan ports. See
[`ARCHITECTURE.md`](ARCHITECTURE.md#guard-reference-baseline) for the stored
fields, caveats, and [extra post-MVP
stages](ARCHITECTURE.md#extra-stages-and-integrations-post-mvp).

## How it works

SurfaceX has three parts that talk only through an HTTP API:

```
 ┌────────────┐      ┌────────────┐      ┌────────────┐
 │ Dashboard  │ ───▶ │    API     │ ◀─── │   Worker   │
 │  Next.js   │      │  FastAPI   │      │   Python   │
 └────────────┘      └─────┬──────┘      └────────────┘
                           │
                     ┌─────▼──────┐
                     │  Postgres  │
                     └────────────┘
```

- **Dashboard** shows programs, scan jobs, and results, and creates new jobs.
- **API** is the single source of truth. It handles auth, validation, scope checks, deduplication, and storage.
- **Worker** runs the scans on a machine you control. It polls the API for jobs and sends results back over outbound HTTPS, so it needs no open ports and never holds database credentials.

Because the parts only share the API contract, each one can be hosted, replaced, or rewritten on its own. The worker could move from Python to Go without touching the rest.

## Tech stack

- **Dashboard:** Next.js, TypeScript, Tailwind CSS, shadcn/ui
- **API:** FastAPI (Python)
- **Database:** PostgreSQL, with `JSONB` for raw tool output
- **Worker:** Python (plain HTTP client), with a pluggable source registry and sequential source runner

## Project structure

```
surfacex/
  api/          # FastAPI backend
  worker/       # Scanner worker
  dashboard/    # Next.js frontend (atomic design + shadcn/ui)
```

### Frontend conventions

The dashboard uses atomic design only: `components/atoms`, `molecules`,
`organisms`, and `templates`; `app/` contains pages. shadcn/ui primitives are
atoms. Do not create feature folders such as `components/programs/`. See
[`ARCHITECTURE.md`](ARCHITECTURE.md#frontend-design-structure).

## Getting started

Requirements: Python 3.12, [uv](https://docs.astral.sh/uv/), [Bun](https://bun.sh/) (or Node.js), and a PostgreSQL database (local or hosted).

```bash
# API
cd api
uv venv --python 3.12
uv pip install -r requirements.txt
# set DATABASE_URL and WORKER_TOKEN, then:
uv run python db/migrate.py   # create/update the schema
uv run uvicorn main:app --reload

# Worker
cd worker
uv venv --python 3.12
uv pip install -r requirements.txt
cp .env.example .env
# set API_URL and WORKER_TOKEN (same token as the API), then:
uv run main.py          # poll forever
uv run main.py --once   # claim at most one job, then exit

# Dashboard
cd dashboard
bun install
cp .env.example .env.local   # API_URL=http://localhost:8000
bun run dev
```

Open <http://localhost:3000>. The browser talks to the API through the
dashboard's `/api/backend/*` rewrite, so the admin session cookie stays
first-party.

### Worker sources

The worker ships nine source modules. Run order is the order in
`ENABLED_SOURCES`; crt.sh should stay last.

- **Free, no key:** `subdomaincenter`, `anubis`, `hackertarget`,
  `certspotter`, `wayback`, `crtsh`.
- **Optional local binary:** `subfinder` (pinned v2.17.0; set `SUBFINDER_BIN`
  or put it on `PATH`).
- **Optional API keys:** `chaos` and `virustotal`. If a key is missing, that
  source is skipped with a warning and recorded in `raw.skipped_sources`.

The code default is `crtsh` only. `.env.example` shows the full keyless list;
enable it only after the worker tests pass and you have done one manual run.
Subfinder is never enabled by default.

### DNS resolution

DNS is a separate job, never chained after discovery. Install `dnsx` (for
example `go install github.com/projectdiscovery/dnsx/cmd/dnsx@latest`) and keep
`worker/resolvers.txt` fresh. Then queue a job with the **DNS resolution** stage
from the dashboard's Queue page. The worker reads every stored hostname for the
program domain and posts one entry per host.

Three timestamps have distinct meanings:

- `last_seen` only moves when discovery finds the hostname again.
- `last_resolved_at` only moves when DNS returns an answer.
- `dns_checked_at` moves whenever DNS was asked, including a negative answer.

A dnsx failure completes the job with an error on the DNS summary card and does
not mark any host unresolved or change its existing answer. The worker also
reports a per-host `dns_status` (`resolved` / `nxdomain` / `error`, from dnsx
`-rcode noerror,nxdomain`): only an explicit NXDOMAIN flips a host to
unresolved and records a change event, while timeouts and other inconclusive
lookups keep the stored state. Older dnsx builds that drop NXDOMAIN JSON lines
report those hosts as `error`.

### HTTP probing

HTTP is a separate job, never chained after DNS. Install ProjectDiscovery's
`httpx` (for example
`go install github.com/projectdiscovery/httpx/cmd/httpx@latest`) and make sure
`HTTPX_BIN` points at it, not at Python's unrelated `httpx` package. The worker
checks the version banner at startup and refuses a binary older than
`HTTPX_MIN_VERSION`.

Only hostnames that resolved within `HTTP_DNS_RECENCY_DAYS` are probed, on the
ports in `HTTPX_PORTS` (80 and 443 by default). One row is stored per host+port:

- A host that does not answer is counted in `checked`, not stored as a service.
- Redirects are followed only when they stay on the same host (`-fhr`), capped
  by `HTTPX_MAX_REDIRECTS`. An off-host `Location` is recorded as the final URL
  but is never requested, so a scan cannot leave its scope through a redirect.
- A page that stops answering is marked stale after three completed runs that
  actually probed it, and recovers when it answers again. Nothing is deleted.
- Services that share a composite signature (status + title + size bucket +
  favicon) across a meaningful share of one domain are flagged wildcard/parked.
- A port-80 row whose final URL is the same host's other port is flagged as a
  sibling redirect and dimmed in the dashboard.

Set `HTTPX_ENABLED=false` to make HTTP jobs fail immediately with a clear
message without probing anything. Queue jobs from the Queue page; a job queued
before DNS has run completes with "run DNS first" instead of silent emptiness.

TLS certificates are grabbed during the same httpx run (`-tls-grab`, no extra
requests) when both the worker's `HTTPX_TLS_GRAB` (default `true`) and the
program's `tls_enabled` setting are on. The leaf cert's issuer, SANs,
validity window and sha256 fingerprint are stored on the service; a renewal
with the same names is not a change event, but a subject/SAN change is
(`cert_changed`). In-scope SANs are fed back as new host candidates tagged
with source `tls`. Screenshots and banner grabbing are not implemented.

### Port scanning

Ports is the first clearly active stage and is opt-in twice over: a program
must set `ports_authorized` (program settings; this also enables the stage),
and the worker must run with `PORTS_ENABLED=true` (default `false`). While
either gate is off, ports jobs complete with a message naming the blocker and
nothing is scanned; in a chain, a blocked ports job does not stop HTTP.

Install ProjectDiscovery's `naabu` and point `NAABU_BIN` at it if needed. The
worker scans each unique eligible IP once (connect scan by default —
`NAABU_SCAN_TYPE=c`; SYN needs raw-socket privileges), at conservative
rate/timeout/concurrency from env vars:

- Eligibility is decided by the API: resolved in-scope IPs with no completed
  ports check within `PORTS_RECENCY_DAYS` (default 14) at the program's
  current profile. Changing profile re-checks IPs sooner.
- Profiles are per program: `top100` (most common 100 ports, default),
  `top1000`, or `full` (all 65535 ports, explicit choice only).
- CDN/WAF IPs (naabu detection) are limited to 80/443 by naabu itself and
  again by the API, and flagged `is_cdn`. Closed ports are not stored.
- New open ports record `port_new` change events (once per IP+port, folded
  into `host_new` for hosts first seen since the last ports run), with the
  first completed run per domain as a quiet baseline.

### Search syntax

The Data page search box (and `GET /data?q=…`) accepts Shodan-style terms,
all ANDed: `tech:wordpress`, `port:443` (HTTP service port *or* open port),
`status:200`, `title:login`, `domain:example.com`, `new:7d` (or bare `new:`
for unacknowledged changes at any age), `cdn:false`. Bare words search
hostnames, CNAMEs, program names and service titles; double quotes keep
phrases together (`title:"login page"`). Invalid syntax returns a friendly
message listing the keys. The same syntax drives the hosts list, the
counts, the services view (`/data/services`), the program HTTP list and the
CSV export (`/data/export.csv`, streamed, formula-escaped, capped by
`EXPORT_MAX_ROWS`). There is no `finding:` key yet — no findings are
collected.

### Configuration

| Variable | Used by | Purpose |
| --- | --- | --- |
| `DATABASE_URL` | API | Postgres connection string |
| `WORKER_TOKEN` | API, Worker | Shared secret for worker authentication |
| `JOB_LEASE_SECONDS` | API | Seconds a claimed job's lease lasts before expiry; the worker heartbeats to renew it (default 120, heartbeat suggested at lease/3) |
| `STUCK_JOB_TIMEOUT_SECONDS` | API | Legacy fallback for jobs claimed before leases: seconds a job may stay `running` with no lease before it is requeued (default 1800) |
| `MAX_JOB_ATTEMPTS` | API | Claims before a stuck job is marked failed (default 3) |
| `CHANGE_EVENT_RETENTION_DAYS` | API | Days change events are kept before deletion (default 90) |
| `HTTP_DNS_RECENCY_DAYS` | API | Only hostnames resolved within this many days are eligible for HTTP (default 30) |
| `PORTS_RECENCY_DAYS` | API | IPs port-scanned within this many days at the current profile are skipped (default 14) |
| `EXPORT_MAX_ROWS` | API | Max rows in one CSV export; larger result sets must narrow filters (default 50000) |
| `ADMIN_USERNAME` | API | Single dashboard admin username |
| `ADMIN_PASSWORD` | API | Single dashboard admin password |
| `SESSION_SECRET` | API | Signs the dashboard login cookie |
| `SESSION_COOKIE_SECURE` | API | Set to `true` on HTTPS; the cookie is HttpOnly + SameSite=Lax |
| `CORS_ALLOWED_ORIGINS` | API | Comma-separated exact browser origins (scheme + host + port) allowed by CORS; deny-by-default when unset, wildcards/malformed entries fail startup (see DEPLOY.md) |
| `API_URL` | Worker, Dashboard | Base URL of the API; worker requires HTTPS unless it points at localhost |
| `ENABLED_SOURCES` | Worker | Comma-separated source names in run order (default `crtsh`) |
| `POLL_INTERVAL_SECONDS` | Worker | Seconds to wait when there is no job (default 5) |
| `JOB_HEARTBEAT_INTERVAL_SECONDS` | Worker | Cap on how often the worker renews a claimed job's lease while it runs (default 30; alias `JOB_HEARTBEAT_SECONDS`; the API's claim-time suggestion is lease/3, the more frequent wins) |
| `SOURCE_DELAY_SECONDS` | Worker | Gap between sources, so providers are never hit together (default 2) |
| `SOURCE_TIMEOUT_SECONDS` | Worker | Default timeout passed to each source (default 60) |
| `SOURCE_RETRY_ATTEMPTS` | Worker | Extra HTTP attempts inside a source (default 1) |
| `SOURCE_MAX_BYTES` | Worker | Default source response cap (default 10 MiB) |
| `WAYBACK_MAX_BYTES` | Worker | Wayback response cap (default 20 MiB) |
| `CRTSH_MAX_BYTES` | Worker | crt.sh response cap (default 20 MiB) |
| `CHAOS_API_KEY` | Worker | Optional Chaos key; the source is skipped without it |
| `VIRUSTOTAL_API_KEY` | Worker | Optional VirusTotal key; the source is skipped without it |
| `VIRUSTOTAL_LIMIT` | Worker | VirusTotal first-page size (default 40) |
| `SUBFINDER_BIN` | Worker | Name or full path to the subfinder executable |
| `SUBFINDER_TIMEOUT_SECONDS` | Worker | Hard subfinder subprocess timeout (default 90) |
| `DNSX_BIN` | Worker | Name or full path to the dnsx executable (default `dnsx`) |
| `DNSX_THREADS` | Worker | dnsx worker threads (default 100) |
| `DNSX_RATE_LIMIT` | Worker | dnsx queries per second (default 200) |
| `DNSX_RETRY` | Worker | dnsx retry count per name (default 2) |
| `DNSX_TIMEOUT_SECONDS` | Worker | Hard dnsx subprocess timeout (default 120) |
| `DNSX_RESOLVERS_FILE` | Worker | Resolver list path, relative to `worker/` (default `resolvers.txt`) |
| `HTTPX_ENABLED` | Worker | Global HTTP kill switch; `false` fails HTTP jobs without probing (default `true`) |
| `HTTPX_TLS_GRAB` | Worker | Grab TLS certificates during HTTP probes; also gated per program by `tls_enabled` (default `true`) |
| `HTTPX_BIN` | Worker | Name or full path to ProjectDiscovery `httpx` (default `httpx`) |
| `HTTPX_MIN_VERSION` | Worker | Refuse an older httpx binary (default `1.6.0`) |
| `HTTPX_PORTS` | Worker | Ports probed by the HTTP stage (default `80,443`) |
| `HTTPX_THREADS` | Worker | httpx worker threads (default 50) |
| `HTTPX_RATE_LIMIT` | Worker | httpx requests per second (default 150) |
| `HTTPX_TIMEOUT_SECONDS` | Worker | Per-request timeout (default 10) |
| `HTTPX_MAX_RUNTIME_SECONDS` | Worker | Hard ceiling for one HTTP run (default 1800) |
| `HTTPX_MAX_HOSTS` | Worker | Refuse an HTTP run above this many hosts (default 5000) |
| `HTTPX_MAX_REDIRECTS` | Worker | Same-host redirect cap (default 5) |
| `HTTPX_RESPONSE_READ_BYTES` | Worker | Body bytes read for hashing and tech detection (default 65536) |
| `PORTS_ENABLED` | Worker | Global ports kill-switch; `false` completes ports jobs as blocked without scanning (default `false`) |
| `NAABU_BIN` | Worker | Name or full path to the naabu executable (default `naabu`) |
| `NAABU_SCAN_TYPE` | Worker | `c` connect scan (default) or `s` SYN scan where privileged |
| `NAABU_RATE` | Worker | naabu packets/second (default 200) |
| `NAABU_THREADS` | Worker | naabu general worker threads (default 25) |
| `NAABU_TIMEOUT_MS` | Worker | Per-port timeout in milliseconds (default 1000) |
| `NAABU_RETRIES` | Worker | naabu retries per port (default 1) |
| `NAABU_MAX_RUNTIME_SECONDS` | Worker | Hard ceiling for one ports run (default 1800) |
| `NAABU_MAX_IPS` | Worker | Refuse/truncate a ports run above this many IPs (default 5000) |
| `API_TIMEOUT_SECONDS` | Worker | API request timeout (default 30) |
| `RETRY_ATTEMPTS` | Worker | Total API attempts per request (default 3) |
| `LOG_LEVEL` | Worker | Stdout log level (default `INFO`) |

The dashboard should call the API through Next.js (rewrites or route handlers), so the browser only ever talks to one origin. That keeps the admin session cookie first-party and avoids cross-site cookie and CSRF problems; set `SESSION_COOKIE_SECURE=true` once the API is on HTTPS.

Keep all secrets in environment variables and never commit them.

## Deployment

SurfaceX is designed to run on free tiers:

- **Dashboard:** Vercel
- **API:** Render
- **Database:** Neon
- **Worker:** your own machine or a small server

Active scanning stages should always run from a machine you control, never from CI or shared sandboxes.

## Roadmap

- [x] Architecture and database design
- [x] API with worker authentication and job endpoints
- [x] Worker with passive subdomain discovery (nine source modules; keyless set is configurable)
- [x] Dashboard with programs, jobs, and results
- [x] DNS resolution as a separate queued stage (`dnsx`)
- [x] HTTP probing on ports 80 and 443 (`httpx`)
- [x] HTTP enrichment (title, technologies, favicon, headers, final URL)
- [x] Cross-program data inventory (one row per hostname)
- [x] Change tracking (new/changed hosts and services, baselines, debounced title/tech changes, "New changes" filter)
- [x] Port scanning stage (`naabu`, top-100/1000/full profiles, CDN limited to web ports)
- [x] TLS certificate info on HTTP services (`-tls-grab`, SAN candidates, `cert_changed` events)
- [ ] Opt-in vulnerability checks
- [ ] DNS brute force with wildcard filtering
- [ ] c99 manual import
- [x] Search syntax across hosts/services (tech/port/status/title/domain/new/cdn) with CSV export
- [ ] Telegram alerts (new or changed hosts and services)
- [ ] Scheduled scans

## Responsible use

SurfaceX is for security testing you are authorized to perform. Only scan targets that are in scope for a program you have permission to test, and follow each program's rules on rate limits and allowed techniques. You are responsible for how you use this tool.

## License

To be decided.