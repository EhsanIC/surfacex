# SurfaceX: MVP Requirements

## Goal

Subdomain discovery and DNS resolution, end to end. A user creates a program with a scope, starts a scan from the dashboard, a worker finds subdomains, the API validates and stores them, and the dashboard shows the results with a "new since last scan" marker. DNS is a second, separately queued job: the worker resolves the stored hostnames and the dashboard shows which ones answer.

**First milestone:** insert one job manually, run the worker, and see subdomains appear in the database.

---

## Not in the MVP

- Core later stages: HTTP probing, port checks, Nuclei.
  - Guard reference: DNS was `shuffledns` + `dnsx` A records; HTTP was
    `httpx --ports 443`; there was no port scanner; Nuclei ran on stored HTTP
    URLs. SurfaceX ships DNS as a separate stage.
- Extra post-MVP stages and integrations: DNS brute force with wildcard
  filtering, HTTP enrichment (favicon, headers, final URL, redirect chain),
  c99 manual import, and Telegram alerts. See `ARCHITECTURE.md`.
- Scheduled scans
- Charts
- Multi-user roles
- Audit log beyond basic job fields

Each of these is a separate small step after the MVP works. The Guard pipeline
and the extra stages are documented in
[`ARCHITECTURE.md`](ARCHITECTURE.md#guard-reference-baseline) and
[`Extra stages`](ARCHITECTURE.md#extra-stages-and-integrations-post-mvp).

---

## 1. Database

### Tables

**programs**
- id
- name
- scope (`TEXT[]`)
- enabled_stages (`TEXT[]`)
- created_at

**jobs**
- id
- program_id
- domain
- stages (`TEXT[]`)
- status (`pending` / `running` / `done` / `failed`)
- started_at
- finished_at
- error
- summary counts (found, new, updated, dropped)
- DNS deltas (newly_resolved, no_longer_resolving)

**subdomains**
- id
- program_id
- hostname
- sources (`TEXT[]`)
- ips (`TEXT[]`), cname, resolved
- last_resolved_at (last successful answer), dns_checked_at (last DNS attempt)
- first_seen
- last_seen
- raw (`JSONB`)
- `UNIQUE (program_id, hostname)`

### Tasks

- [x] Write `api/schema.sql`
- [x] Choose local database: Docker Postgres or Neon
- [x] Write `api/seed.py` to insert one program and one test job

---

## 2. API (FastAPI)

### Worker endpoints

- [x] Worker token auth (header check, separate from user login)
- [x] `GET /worker/jobs/next`: return one pending job and mark it `running` (use `FOR UPDATE SKIP LOCKED`)
- [x] `POST /worker/jobs/{id}/results`:
  - check the job exists and is `running`
  - validate the payload with Pydantic
  - normalize hostnames (lowercase, strip `*.` and trailing dots)
  - check each result against the program scope and drop anything outside it
  - upsert subdomains (`INSERT ... ON CONFLICT DO UPDATE`), set `first_seen` or `last_seen`
  - mark the job `done` and store summary counts
  - run the write steps in one transaction
  - return `{ "status": "ok", "found": N, "new": N, "updated": N, "dropped": N }`; the counts always satisfy `found = new + updated + dropped` (`dropped` is out-of-scope only, invalid hostnames are logged and not counted)
- [x] `POST /worker/jobs/{id}/fail`: mark the job `failed` and store the error message
- [x] `GET /worker/jobs/{id}/hostnames`: stored hostnames for a running DNS job
- [x] DNS results in `POST /worker/jobs/{id}/results`: one entry per host, `dns_checked_at` for every checked host, `last_resolved_at` only on success; a dnsx failure completes the job with `jobs.error` and changes no host
- [x] Re-queue jobs stuck in `running` for too long

### Dashboard endpoints

- [x] `GET /programs`
- [x] `POST /programs` (name and scope)
- [x] `POST /jobs` (create a scan job)
- [x] `GET /jobs` and `GET /jobs/{id}`
- [x] `GET /programs/{id}/subdomains` with a "new since last scan" filter
- [x] `GET /programs/{id}/dns-summary`: DNS totals, latest deltas, and the last DNS error
- [x] Basic login: a single admin user from an environment variable
- [x] `GET /auth/me` and `POST /auth/logout` for dashboard session handling

### Configuration

| Variable | Purpose |
| --- | --- |
| `DATABASE_URL` | Postgres connection string |
| `WORKER_TOKEN` | Shared secret for worker auth |
| `STUCK_JOB_TIMEOUT_SECONDS` | Seconds a job may stay `running` before it is requeued (default 1800) |
| `MAX_JOB_ATTEMPTS` | Claims before a stuck job is marked failed (default 3) |
| Admin credentials | Single admin login for the dashboard |

---

## 3. Worker (Python)

- [x] Read `API_URL` and `WORKER_TOKEN` from environment variables
- [x] Main loop: poll `/worker/jobs/next`, sleep when there is nothing, back off on errors
- [x] Run crt.sh with a timeout and a shared sequential source framework
- [x] Add keyless sources: subdomain.center, Anubis, HackerTarget, Cert Spotter, Wayback
- [x] Add optional Chaos/VirusTotal modules, skipped cleanly without keys
- [x] Add optional subfinder module with a hard timeout and missing-binary error
- [x] Light cleaning: lowercase, strip `*.` and trailing dots, dedupe within the run
- [x] Tag each result with its source (the API attaches the job ID)
- [x] Post results with the raw per-source run details
- [x] Run `dnsx` as a separate stage: hostnames on stdin, A/AAAA/CNAME JSONL, wildcard filtering, validated and scoped input
- [x] A dnsx failure posts an error summary and completes the job without marking hosts unresolved
- [x] On failure, post to `/worker/jobs/{id}/fail` with the error
- [x] Retry with backoff on network errors so results are not lost

---

## 4. Dashboard (Next.js)

- [ ] Login page
- [ ] Programs list
- [ ] Form to create a program with its scope
- [ ] "Start scan" button on a program (creates a job)
- [ ] Jobs list showing status (pending, running, done, failed)
- [ ] Subdomain results table per program with `first_seen` and a "new" badge

---

## 5. Safety checklist

- [ ] `.gitignore` in the root covers `.env`, `worker/reference/`, `.venv/`, `node_modules/`, `.next/`
- [ ] No secrets committed (`WORKER_TOKEN`, database URL)
- [ ] Scope is enforced in the API, never trusted from the worker
- [ ] Worker runs on a machine you control
- [ ] Dashboard is behind a login

---

## Build order

1. Schema and `seed.py`
2. `GET /worker/jobs/next` and `POST /worker/jobs/{id}/results`, tested with curl
3. Worker, until the first milestone works
4. Read endpoints and `POST /jobs`
5. Dashboard pages
6. Dashboard auth, failure handling, stuck-job re-queue

---

## Definition of done

- A user logs in, creates a program, and clicks "Start scan"
- The worker picks up the job and finds subdomains
- The API stores only in-scope results, without duplicates
- The dashboard shows the results, with new ones marked
- A failed scan shows as `failed` with an error message


## Neon setup prompt
Set up this app on Neon.
1. `npm i -g neon@latest`. If that fails, use `npx neon@latest` in place of `neon`.
   If a neon command opens a browser sign-in, tell me to finish it there. If that times out or fails, ask me to run `neon login`, then retry.
2. In the project root:
   neon init -y --org-id org-green-silence-56152572 --project-id twilight-heart-02684942 --branch production --services postgres
3. `neon deploy`. It provisions the services in neon.ts and pulls their env vars into `.env.local` (or `.env` if it exists).
4. Wire each service into the app's code using those env vars. Consult the installed Neon agent skills for best practices, e.g., what database driver to use given the app architecture and hosting runtime.
5. Prove it works: `npm run build` must pass, then start the app, each wired service must be tested to prove it works end to end.
6. Report what changed, the command output that proves step 5, and anything that failed.


## folder structure
surfacex/
  .gitignore                  # .env, .env.*, worker/reference/, .venv/, node_modules/, .next/, __pycache__/
  README.md
  docs/
    mvp-requirements.md
  worker/reference/Guard/     # old Guard code, read-only, not committed

  api/
    main.py                   # create app, middleware, include_router, /health
    config.py                 # read env vars once (DATABASE_URL, WORKER_TOKEN, admin login)   (later)
    schemas.py                # Pydantic request/response models
    dependencies.py           # require_worker, require_admin                                  (later)
    requirements.txt
    requirements-dev.txt      # pytest, httpx
    pytest.ini
    .env.example              # committed, with dummy values
    .env                      # not committed
    .env.test                 # not committed

    db/
      __init__.py             # re-exports database_url / pool
      connection.py           # database_url(), connection pool
      migrate.py
      seed.py
      migrations/
        001_init.sql

    middleware/
      __init__.py
      auth.py                 # worker token check

    routers/
      __init__.py
      worker.py               # /worker/jobs/next, /worker/jobs/{id}/results, /worker/jobs/{id}/fail
      auth.py                 # POST /auth/login, GET /auth/me, POST /auth/logout
      dashboard.py            # programs, jobs, subdomains (admin session)

    services/
      __init__.py
      hostnames.py            # normalize_hostname, clean_source, in_scope
      stuck_jobs.py           # re-queue jobs stuck in running

    tests/
      conftest.py
      test_hostnames.py
      test_worker.py
      test_stuck_jobs.py
      test_programs.py        #                                                                (later)
      api/
      
    schemas/
      __init__.py
      worker.py        # SubdomainIn, ResultsIn, FailIn
      programs.py      # later
      jobs.py          # later
      subdomains.py    # later

  worker/
    main.py                   # loop: poll, run job, post results, back off
    config.py                 # API_URL, WORKER_TOKEN, timeouts
    client.py                 # API calls with retry and backoff
    cleaning.py               # lowercase, strip, dedupe within the run
    stages/
      __init__.py             # SUPPORTED_STAGES
      subdomains.py           # runs sources, merges results, builds payload
    sources/
      __init__.py             # registry: one entry per source
      base.py                 # Source protocol + FetchResult
      runner.py               # sequential queue with a delay
      http.py                 # shared retry, timeout, User-Agent, byte cap
      subdomaincenter.py      # keyless HTTP source
      anubis.py               # keyless HTTP source
      hackertarget.py         # keyless HTTP source
      certspotter.py          # keyless HTTP source
      wayback.py              # keyless HTTP source
      chaos.py                # optional, CHAOS_API_KEY
      virustotal.py           # optional, VIRUSTOTAL_API_KEY
      subfinder.py            # optional local binary
      crtsh.py                # HTTP query with timeout and SAN filtering
    requirements.txt
    requirements-dev.txt
    pytest.ini
    WORKER.md                 # build guide and design notes
    .env.example
    .env                      # not committed
    tests/
      test_cleaning.py
      test_crtsh.py
      test_runner.py
      test_subdomains_stage.py
      test_client.py
      test_main.py

  dashboard/
    package.json
    tsconfig.json
    next.config.ts
    components.json           # shadcn/ui; ui alias -> components/atoms
    .env.example              # API_URL
    .env.local                # not committed
    proxy.ts                  # redirect to /login when no session
    app/
      layout.tsx
      globals.css
      login/
        page.tsx
      (app)/                  # route group for logged-in pages
        layout.tsx            # nav, session check
        programs/
          page.tsx            # programs list + create form
          [id]/
            page.tsx          # server page; validates the program id
            program-detail.tsx # results, jobs, "Start scan" client UI
        jobs/
          page.tsx            # jobs list with status
    components/
      atoms/                  # shadcn/ui primitives, buttons, badges, table
      molecules/              # form fields, status rows, stat cards
      organisms/              # login form, programs table, jobs table
      templates/              # auth shell, app shell
    lib/
      api.ts                  # apiFetch + API error formatting
      format.ts               # date and number formatting
      types.ts                # response types matching the API
      utils.ts                # shadcn cn() helper
    hooks/                    # programs, jobs, and subdomain data hooks

## What stays where
  File	Contains
  main.py	Create app, add middleware, include_router lines, /health
  routers/worker.py	/worker/jobs/next, /worker/jobs/{id}/results, /worker/jobs/{id}/fail
  services/hostnames.py	Cleaning and scope functions
  schemas.py	SubdomainIn, ResultsIn, FailIn

## "find all the implicit state machines in my app."

## few improvements
A few improvements, in order of value:

Make auth default-deny at the router level. Attach the dependency to the router so a new route can't forget it:
python
admin_router = APIRouter(dependencies=[Depends(require_admin)])
worker_router = APIRouter(prefix="/worker", dependencies=[Depends(require_worker)])

Moving the worker routes under /worker/... also makes the split obvious from the URL.

Compare secrets in constant time. Use secrets.compare_digest for both the worker token and the admin password, not ==.
Check cookie settings and where the dashboard calls the API. Set HttpOnly, Secure and SameSite=Lax. If the Next.js dashboard and the API are on different domains, cross-site cookies get awkward and CSRF becomes a real risk. The easiest fix is to proxy API calls through Next.js (rewrites or route handlers) so the browser only ever talks to one origin.
Rate-limit /auth/login. Even a simple in-memory counter per IP is enough for the MVP.
Check job state in the worker routes. results and fail should only work on a job that is currently running, so a replayed or buggy worker call can't overwrite finished data. This is integrity rather than auth, but it matters for the worker.

## Gotchas
- Rate limit: 5 failed logins per IP in 5 minutes → 429. It's in-memory, so restart the API to reset.
- Login doesn't touch the DB. POST /auth/login only checks env credentials, so it succeeds even if Neon is asleep/unreachable — but /programs will then fail. Hit GET /health first to confirm the API is up.
- Weak credentials: admin/admin plus DEMO_MODE=true is fine locally, but change both before any deploy.
