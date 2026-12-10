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
| HTTP probing | Status, title, technology | Yes, rate limited |
| Ports | TCP connect check on allowed ports; new in SurfaceX, Guard only probed 443 | Yes, 80 and 443 by default |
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
not mark any host unresolved or change its existing answer.

### Configuration

| Variable | Used by | Purpose |
| --- | --- | --- |
| `DATABASE_URL` | API | Postgres connection string |
| `WORKER_TOKEN` | API, Worker | Shared secret for worker authentication |
| `STUCK_JOB_TIMEOUT_SECONDS` | API | Seconds a job may stay `running` before it is requeued (default 1800) |
| `MAX_JOB_ATTEMPTS` | API | Claims before a stuck job is marked failed (default 3) |
| `ADMIN_USERNAME` | API | Single dashboard admin username |
| `ADMIN_PASSWORD` | API | Single dashboard admin password |
| `SESSION_SECRET` | API | Signs the dashboard login cookie |
| `SESSION_COOKIE_SECURE` | API | Set to `true` on HTTPS; the cookie is HttpOnly + SameSite=Lax |
| `ALLOWED_ORIGINS` | API | Comma-separated dashboard origins allowed by CORS |
| `API_URL` | Worker, Dashboard | Base URL of the API; worker requires HTTPS unless it points at localhost |
| `ENABLED_SOURCES` | Worker | Comma-separated source names in run order (default `crtsh`) |
| `POLL_INTERVAL_SECONDS` | Worker | Seconds to wait when there is no job (default 5) |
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
- [ ] HTTP probing and limited port checks
- [ ] Opt-in vulnerability checks
- [ ] DNS brute force with wildcard filtering
- [ ] HTTP enrichment (favicon, headers, final URL, redirect chain)
- [ ] c99 manual import
- [ ] Telegram alerts (new or changed hosts and services)
- [ ] Scheduled scans

## Responsible use

SurfaceX is for security testing you are authorized to perform. Only scan targets that are in scope for a program you have permission to test, and follow each program's rules on rate limits and allowed techniques. You are responsible for how you use this tool.

## License

To be decided.