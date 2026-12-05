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
  worker/       # Python script
  dashboard/    # Next.js
  reference/    # old Guard code, for reading only (git-ignored)
  docker-compose.yml   # local Postgres (optional)
  .gitignore
  README.md
```

- **Vercel** uses `dashboard/` as its Root Directory.
- **Render** uses `api/` as its Root Directory.
- The old Guard code lives in `reference/guard-old/`, outside the tracked code. Useful pieces are ported into the worker one at a time. Check it for secrets before use.
- Split into separate repos later only if the worker becomes its own product, someone else works on one part, or deploy permissions need to differ.

## Scan stages and risk limits

SurfaceX runs five stages, and each one that touches the target is limited by default.

| Stage | What it does | Touches the target | Default limits |
| --- | --- | --- | --- |
| Subdomains | subdomain.center, Anubis, HackerTarget, Cert Spotter, Wayback, subfinder, crt.sh (optional Chaos/VirusTotal) | No, third-party sources only | On by default; sources configured per worker |
| DNS | Resolve names and read records | DNS servers only | On by default, low query rate |
| HTTP probing | Status, title, technology | Yes | One or two requests per host, low rate, short timeout |
| Ports | TCP connect check | Yes | Ports 80 and 443 only; extra ports must be allowlisted per program |
| Vulnerabilities | Nuclei with safe templates | Yes | Opt-in per program, safe templates only, findings flagged for manual review |

- **Scope is enforced in the API.** A stage that touches the target never runs on anything not marked in scope.
- **Stages are opt-in per program.** Subdomains and DNS can be default; HTTP, ports, and vulnerabilities are turned on deliberately.
- **Limits live with the program.** Rate, request cap per host, and allowed ports are stored per program and sent to the worker with each job.
- **Audit log.** Every scan records who started it, on what target, with which stages, and when.
- **Active stages run from a machine you control,** never from CI or free sandboxes, and never as an open scanner for visitors of the demo.
- **Results are stored per stage,** each in its own table linked to the subdomain, so stages can ship one at a time.

## Decisions so far

- **Worker talks to the API, not the database.** Outbound HTTPS only, so no open ports or public IP are needed. Database credentials stay on the server.
- **API backend: FastAPI.** Lighter than Django and generates OpenAPI docs for the Next.js side. Single `main.py` at first; split into modules only when it grows.
- **Database: Postgres** with a `JSONB` column for raw tool output. Handles relationships, deduplication, and "new since last scan" queries cleanly, and also acts as the job queue (`FOR UPDATE SKIP LOCKED`). Arrays (`TEXT[]`) are used for scope, stages, and sources.
- **Worker language: Python first,** with `requests` as the only package to start. Go is an option later for a single binary and heavy concurrency. The API contract stays the same, so swapping is easy.
- **Tooling:**
  - Python 3.12, with one `uv` virtual environment per folder (`api/` and `worker/`). Each has its own `requirements.txt`.
  - Dashboard created with `create-next-app` using Bun (`bun run dev`, `bun add`). Don't mix in `npm install`.

## API contract (first version)

- `GET /worker/jobs/next` returns a pending job (domain, enabled stages, and limits such as ports and rate) and marks it `running`.
- `POST /worker/jobs/{id}/results` receives results for the stages that ran (subdomains, DNS, HTTP, ports, findings) plus raw output, then marks the job `done`.
- Authentication uses a long random worker token sent in a header. Keep it separate from user logins so it can be revoked on its own.

## Worker modules

The worker is a plain Python HTTP client. It never opens a port and never holds
database credentials. Each source and each save step has its own module:

```text
worker/
  main.py          # poll loop, --once, SIGINT/SIGTERM
  config.py        # env + worker/.env, API_URL validation
  client.py        # /worker/jobs calls with retries and backoff
  cleaning.py      # normalize, dedupe, merge sources per host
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
5. Later stages, one at a time: DNS, HTTP probing, limited port checks, then opt-in vulnerability checks. Scraping and scheduling come after that.

**First milestone:** insert one job manually, run the worker, and see subdomains appear in the database.

## Current status

- API is built: admin session auth, worker token auth, programs/jobs/subdomains, and stuck-job recovery.
- Worker is built: poll loop, shared HTTP source helper, five keyless HTTP sources, optional Chaos/VirusTotal, an optional subfinder module, crt.sh, sequential source runner, multi-source results, and unit tests.
- Dashboard is next: programs, scan jobs, results, and the "new since last scan" view.
- DNS, HTTP probing, ports, and vulnerabilities remain deferred. `crtsh_pg`, `--drain`, and Task Scheduler setup are separate later milestones.

## Safety and scope

- Only scan programs where you are authorized, and enforce scope in the API.
- Put a login in front of the dashboard, since it holds recon data.
- Keep secrets in environment variables, not in the repo. Never commit `WORKER_TOKEN` or the Neon connection string.
- Keep active steps (DNS brute force, httpx, nuclei) slow and within each program's rules.

## Open decisions

- Local database for development: Docker Postgres, or Neon from day one.
- Whether each hosting provider accepts signups from Iran.