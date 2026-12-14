# SurfaceX: Architecture Plan

A short summary of the current plan for building SurfaceX (previously Guard), a low-risk attack surface scanner covering subdomains, DNS, HTTP probing, ports, and vulnerabilities, as an API, a dashboard, and a separate scanner worker.

## Overview

Three parts, kept separate so each can be hosted and swapped independently:

- **Dashboard:** Next.js. Shows programs, scan jobs, and results, and creates new scan jobs.
- **API:** the single source of truth. Handles auth, validation, scope checks, deduplication, and storage.
- **Worker:** a small script that does the scanning on your own machine or a server and reports back to the API.

## Repository layout

One repo (monorepo) for now. Each part deploys from its own folder, and the parts only talk through the API contract, so splitting later is easy.

```
surfacex/
  api/          # FastAPI
  worker/       # Python script; reference/Guard/ inside is git-ignored
  dashboard/    # Next.js
  docker-compose.yml   # local Postgres (optional)
  .gitignore
  README.md
```

- **Vercel** uses `dashboard/` as its Root Directory.
- **Render** uses `api/` as its Root Directory.
- The old Guard code lives in `worker/reference/Guard/`, outside the tracked code. Useful pieces are ported into the worker one at a time. Check it for secrets before use.
- Split into separate repos later only if the worker becomes its own product, someone else works on one part, or deploy permissions need to differ.

## Scan stages and risk limits

SurfaceX runs five stages, and each one that touches the target is limited by default.

| Stage | What it does | Touches the target | Default limits |
| --- | --- | --- | --- |
| Subdomains | subdomain.center, Anubis, HackerTarget, Cert Spotter, Wayback, subfinder, crt.sh (optional Chaos/VirusTotal) | No, third-party sources only | On by default; sources configured per worker |
| DNS | Resolve names and read records | DNS servers only | On by default, low query rate |
| HTTP probing | Status, title, technology, favicon, body hash | Yes | On by default; one or two requests per host on 80/443, low rate, short timeout |
| Ports | `naabu` connect scan of unique resolved IPs | Yes | Opt-in twice over (per-program `ports_authorized` + worker `PORTS_ENABLED`, both default off); top-100 most-common profile by default (top-1000/full by explicit per-program choice); CDN IPs limited to 80/443 |
| Vulnerabilities | Nuclei with safe templates | Yes | Opt-in per program, safe templates only, findings flagged for manual review |

- **Scope is enforced in the API.** A stage that touches the target never runs on anything not marked in scope.
- **Stages are opt-in per program.** Subdomains, DNS and HTTP are on by default; ports and vulnerabilities are turned on deliberately.
- **Limits live with the program.** Rate, request cap per host, and allowed ports are stored per program and sent to the worker with each job.
- **Audit log.** Every scan records who started it, on what target, with which stages, and when.
- **Active stages run from a machine you control,** never from CI or free sandboxes, and never as an open scanner for visitors of the demo.
- **Results are stored per stage,** each in its own table linked to the subdomain, so stages can ship one at a time.

## Guard reference baseline

The old Guard code lives in `worker/reference/Guard/` and is git-ignored. It is
a behavior reference, not a code template: parts of it are broken or
environment-specific. The pipeline it actually ran was:

```text
enum/          subfinder, crt.sh, chaos, wayback, VirusTotal
   -> Subdomains          hostname + providers
ns/            shuffledns wildcard filter + dnsx A records
   -> LiveSubdomains      ips, cdn (always empty)
http/          httpx --ports 443
   -> http                tech, title, status_code, headers,
                          url, final_url, favicon
nuclei/        nuclei on stored http.url
   -> Telegram only       findings are not persisted
```

| Stage | What Guard actually did |
| --- | --- |
| Subdomains | Ran `subfinder`, `crt.sh`, Chaos, Wayback, and VirusTotal; stored each host with its provider names. |
| DNS | Used `shuffledns` to filter wildcards and `dnsx` to resolve A records into `LiveSubdomains`. This was the liveness check. |
| HTTP | Ran `httpx` on DNS-live hosts with `--ports 443` and stored service metadata. It did not probe port 80. |
| Nuclei | Ran `nuclei` against stored `http.url` values and sent results to Telegram; findings were not saved. |

**Stored data**

| Collection | Fields |
| --- | --- |
| `Subdomains` | `program_name`, `subdomain`, `scope`, `providers`, `created_date`, `last_update` |
| `LiveSubdomains` | `program_name`, `subdomain`, `scope`, `ips`, `cdn`, `created_date`, `last_update` |
| `http` | `program_name`, `subdomain`, `scope`, `ips`, `tech`, `title`, `status_code`, `headers`, `url`, `final_url`, `favicon`, `created_date`, `last_update` |

`cdn` was always written as an empty string. CDN classification and CNAME/TXT
storage are TODOs in the reference, not working features.

**Notifications:** Guard sent Telegram messages for a new live subdomain, a new
HTTP service, and changes to a service's title, status code, or favicon.

**What Guard did not do**

- No port scanner and no port range. `httpx --ports 443` is a single-port HTTP
  probe, not a scan.
- No raw TCP liveness check. "Online" meant DNS-resolved; "web live" meant
  port 443 answered an HTTP(S) request.
- No port 80 probe.
- No response-body storage, screenshots, or persistent Nuclei findings.
- No CDN detection, private-IP filtering, or CNAME/TXT fields.

**Reference caveats:** `guard_http.py` can hit an unbound `live_subs` when no
DNS-live hosts exist and assumes one JSON object per `httpx` call. `app.py` has
route and casing inconsistencies (`Http` vs `http`,
`/api/http/provider/<program>`). `ns/` needs zsh, `~/.resolvers`,
`shuffledns`, `massdns`, and `dnsx`. Do not copy these paths verbatim.

**How SurfaceX differs:** DNS, HTTP probing, ports, and nuclei become separate
API-visible stages. The Ports stage is new; it is not inherited from Guard.
Nuclei findings are stored and opt-in. Scope and limits stay in the API.

## Extra stages and integrations (post-MVP)

These are deliberately outside the five core stages. Ship them one at a time
after the MVP and the core later stages work.

| Extra item | Type | What it adds | Default |
| --- | --- | --- | --- |
| DNS brute force | Active stage | Wordlist-based discovery plus wildcard filtering before brute force and HTTP probing. | Off |
| HTTP enrichment | HTTP sub-stage | Favicon hash, response headers, final URL, and redirect chain on top of status/title/tech. | Off |
| c99 import | Manual source | Import a c99 JSON export and tag results with `c99`. | Manual only |
| Telegram alerts | Integration | Notify on new or changed hosts and services, like Guard did. | Off |

- **Wildcard filtering belongs inside DNS brute force.** It is a prerequisite,
  not a separate stage: filter wildcards before brute force and before HTTP
  probing, or results become noisy.
- **DNS brute force is the highest-risk extra.** It is active DNS traffic; cap
  the wordlist, rate, and total queries per job, and require an explicit
  per-program allowlist.
- **HTTP enrichment adds requests and fields.** Keep it opt-in per program and
  store the new fields alongside the existing HTTP result.
- **c99 import is passive and manual.** It adds no target traffic; the operator
  uploads the JSON export.
- **Telegram is an outbound integration, not a scan stage.** Keep the token and
  chat ID in environment variables, never in logs or the repo.

## Decisions so far

- **Worker talks to the API, not the database.** Outbound HTTPS only, so no open ports or public IP are needed. Database credentials stay on the server.
- **API backend: FastAPI.** Lighter than Django and generates OpenAPI docs for the Next.js side. Single `main.py` at first; split into modules only when it grows.
- **Database: Postgres** with a `JSONB` column for raw tool output. Handles relationships, deduplication, and "new since last scan" queries cleanly, and also acts as the job queue (`FOR UPDATE SKIP LOCKED`). Arrays (`TEXT[]`) are used for scope, stages, and sources.
- **Worker language: Python first,** with `requests` as the only package to start. Go is an option later for a single binary and heavy concurrency. The API contract stays the same, so swapping is easy.
- **Tooling:**
  - Python 3.12, with one `uv` virtual environment per folder (`api/` and `worker/`). Each has its own `requirements.txt`.
  - Dashboard created with `create-next-app` using Bun (`bun run dev`, `bun add`). Don't mix in `npm install`.

## API contract (first version)

- `GET /worker/jobs/next` returns a pending job (domain, enabled stages, and limits such as ports and rate) and marks it `running`. A job carries exactly one stage.
- `POST /worker/jobs/{id}/results` receives results for the one stage that ran (`subdomains` or `dns`) plus raw output, then marks the job `done`. It never queues a follow-up job.
- `GET /worker/jobs/{id}/hostnames` returns the stored hostnames for a running DNS job's domain.
- Worker authentication uses a long random token sent in a header. Keep it separate from user logins so it can be revoked on its own.
- Dashboard authentication uses `POST /auth/login`, `GET /auth/me`, and `POST /auth/logout` with a signed HttpOnly session cookie.
- Dashboard data uses `GET/POST /programs`, `GET/POST /jobs`, `GET /jobs/{id}`, and `GET /programs/{id}/subdomains?new=true`.

## Worker modules

The worker is a plain Python HTTP client. It never opens a port and never holds
database credentials. Each source and each save step has its own module:

```text
worker/
  main.py          # poll loop, --once, SIGINT/SIGTERM
  config.py        # env + worker/.env, API_URL validation
  client.py        # /worker/jobs calls with retries and backoff
  cleaning.py      # normalize, dedupe, merge sources per host
  dnsx.py          # dnsx subprocess runner and JSONL parser
  resolvers.txt    # default dnsx resolver list
  sources/
    base.py             # Source protocol, FetchResult, SourceResult
    http.py             # shared retry, timeout, User-Agent, byte cap
    runner.py           # sequential queue with a delay between sources
    subdomaincenter.py  # keyless HTTP source
    anubis.py           # keyless HTTP source
    hackertarget.py     # keyless HTTP source
    certspotter.py      # keyless HTTP source
    wayback.py          # keyless HTTP source
    chaos.py            # optional, CHAOS_API_KEY
    virustotal.py       # optional, VIRUSTOTAL_API_KEY
    subfinder.py        # optional local binary
    crtsh.py            # keyless HTTP source, runs last
    __init__.py         # registry: adding a source is one file + one entry
  stages/
    subdomains.py  # run sources, merge, build the results payload
    dns.py         # resolve stored hosts, build the DNS results payload
```

A source only fetches. The stage merges. The client posts to
`POST /worker/jobs/{id}/results`, which is the worker's "save" step. Adding a
new source does not change the stage or the API contract. Sources run
sequentially with `SOURCE_DELAY_SECONDS` between them. Missing optional keys
(or a missing subfinder binary used as a source) skip that source and are
recorded in `raw`; a job fails only when every source fails or is skipped.

The results payload sends one entry per host with a `sources` array. On
conflict the API unions the incoming sources into the stored array, so a later
scan never loses an earlier source. Per-source `count`, `dropped`,
`duration_ms`, and `error` are stored in `raw`.

## Frontend design structure

The dashboard uses **atomic design only** for UI code and **shadcn/ui** for
primitives. Do not add feature folders such as `components/programs/` or
`components/jobs/`.

```text
dashboard/
  app/                    # routes/pages; compose, do not hold reusable UI
  components/
    atoms/                # smallest elements; shadcn/ui primitives live here
    molecules/            # small compositions with one purpose
    organisms/            # page sections
    templates/            # page shells and layouts
  lib/                    # API client, auth, types, utilities
  hooks/                  # reusable client hooks only
```

| Layer | Contains | Examples |
| --- | --- | --- |
| Atoms | Smallest visual elements; shadcn/ui primitives | Button, Input, Label, Badge, Table primitives, Dialog |
| Molecules | Two or three atoms with one job | Form field, status badge, stat card, job status row |
| Organisms | A full section of a page | Login form, program create form, programs table, jobs table, subdomain table, app nav |
| Templates | Page-level shells with slots | Auth shell, authenticated app shell |
| Pages | Route files in `app/` | `/login`, `/programs`, `/programs/[id]`, `/jobs` |

Rules:

- **No feature folders.** Choose the atomic layer by scope, not by feature.
- **shadcn/ui is the only component library.** Generated primitives are atoms.
  Configure `components.json` so `aliases.ui` points at
  `@/components/atoms`, not a separate `components/ui` layer.
- **Pages compose; templates lay out.** Prefer data fetching in pages and
  server components, then pass plain props into organisms.
- **Atoms and molecules stay presentational.** No API calls and no route
  knowledge.
- **One component per file.** File name matches the component.

## Who cleans what

- **Worker (light cleaning):** lowercase, strip `*.` prefixes and trailing dots, drop duplicates within the run, tag each result with its source, and include per-source run details in the raw output. Sources may drop their own obvious noise (crt.sh SANs outside the requested domain); this is not the program scope check.
- **API (authoritative):** validate the payload, check results against the program scope, deduplicate against stored data, merge sources per host, mark new subdomains, and update job status.

## Hosting ($0 target)

- **Dashboard:** Vercel free tier.
- **API:** Render free tier. It sleeps when idle, so the first request after a pause is slow, which is fine for a demo. Custom domains are supported if you bring your own domain.
- **Database:** Neon (Postgres).
- **Worker:** your own machine for demos. Later, run the same Docker image on an always-on free tier such as Northflank, or a cheap VPS.
- Check that each provider accepts signups from Iran before committing.

## Development order

Develop and test locally first, commit and push to GitHub from the start, then do a first small deploy once the first slice works (API on Render, database on Neon, local worker pointing at the hosted API). This catches hosting problems early. Deploy the dashboard when it has something to show.

## Build order

1. Database schema.
2. API with auth and the two worker endpoints.
3. Worker (crt.sh first, then the keyless source modules and optional subfinder, with timeouts, retry with backoff, and sleep between polls).
4. Dashboard: programs, scan jobs, results, and a "new since last scan" view.
5. Later stages, one at a time: HTTP probing, limited port checks, then opt-in vulnerability checks. Scraping and scheduling come after that.
6. Extra stages and integrations after those: DNS brute force, HTTP enrichment, c99 import, Telegram alerts. See [Extra stages and integrations](#extra-stages-and-integrations-post-mvp).

**First milestone:** insert one job manually, run the worker, and see subdomains appear in the database.

## Current status

- API is built: admin session auth, worker token auth, programs/jobs/subdomains, and lease-based stuck-job recovery (claim stamps `locked_at`/`lease_expires_at`/`worker_id`; the worker renews via `POST /worker/jobs/{id}/heartbeat`; expiry requeues with a legacy `started_at` fallback for pre-lease jobs).
- Worker is built: poll loop, shared HTTP source helper, five keyless HTTP sources, optional Chaos/VirusTotal, an optional subfinder module, crt.sh, sequential source runner, multi-source results, and unit tests.
- Dashboard is built: programs, jobs, results, DNS summary, and the "new since last scan" view.
- DNS is built as a separate queued stage: `worker/dnsx.py`, `worker/stages/dns.py`, `POST /worker/jobs/{id}/results` with `dns`, and per-host `ips`, `cname`, `resolved`, `last_resolved_at`, and `dns_checked_at`.
- HTTP probing is built as a separate queued stage: `worker/httpx_runner.py`, `worker/stages/http.py`, `http_services` keyed by host+port, and `POST /worker/jobs/{id}/results` with `http`. It probes only DNS-resolved hosts on 80/443, defaults on for programs, flags wildcard/parked pages by body hash, and marks services stale after repeated misses.
- Change tracking is built (Technical Roadmap Guide Phase 2): the API records `changes` events during ingest (new/resolved/unresolved hosts, IP/CNAME changes, new and status/title/tech-changed services), quiet per program+domain+stage baselines with a data-only backfill, title/tech debouncing via `pending_title`/`pending_tech`, and DNS `dns_status` where only an explicit NXDOMAIN flips a host to unresolved. Dashboard reads use `GET /programs/{id}/changes` (+ counts/acknowledge) and the Data page "New changes" filter.
- Ports is built as a separate queued stage between DNS and HTTP: `worker/naabu_runner.py`, `worker/stages/ports.py`, `open_ports` keyed by program+IP+port+protocol plus `ip_port_checks` recency, `GET /worker/jobs/{id}/ips` eligibility (unique IPs, `PORTS_RECENCY_DAYS` + profile), per-program `ports_authorized`/`port_profile` with the worker's global `PORTS_ENABLED` gate (blocked jobs explain themselves and do not stop a chain; tool failures do), CDN IPs recorded only on 80/443 with `is_cdn`, and baseline-gated `port_new` events folded for hosts created since the last ports run.
- TLS certificate info is built into the HTTP stage: `httpx -tls-grab` during the existing probe (gated by the worker's `HTTPX_TLS_GRAB` and the program's `tls_enabled`), leaf cert stored on `http_services`, `cert_changed` only on subject/SAN-set changes (renewals quiet), in-scope SANs fed back as `tls`-tagged host candidates. Screenshots and banner grabbing remain deferred (screenshots later, if built: files on the API host disk + metadata rows).
- Search (Phase 5) is built: one server-side `q` parser (`services/search_query.py`: tech/port/status/title/domain/new/cdn + free text, quoted phrases, friendly 400s) shared by the hosts list/counts, a services-mode view (`GET /data/services`, same parser), the program HTTP list, and a streamed formula-escaped CSV export (`GET /data/export.csv`, `EXPORT_MAX_ROWS` cap checked by count first). Native Postgres trigram/GIN indexes only (0010/0015); no separate search engine. `finding:` is reserved until a findings collector exists.
- Vulnerabilities remain deferred. `crtsh_pg`, `--drain`, and Task Scheduler setup are separate later milestones.
- Extra stages and integrations are documented but not scheduled: DNS brute force, HTTP enrichment, c99 import, and Telegram alerts.

## Safety and scope

- Only scan programs where you are authorized, and enforce scope in the API.
- Put a login in front of the dashboard, since it holds recon data.
- Keep secrets in environment variables, not in the repo. Never commit `WORKER_TOKEN` or the Neon connection string.
- Keep active steps (DNS brute force, httpx, nuclei) slow and within each program's rules.

## Open decisions

- Local database for development: Docker Postgres, or Neon from day one.
- Whether each hosting provider accepts signups from Iran.