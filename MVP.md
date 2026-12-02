# SurfaceX: MVP Requirements

## Goal

Subdomain discovery, end to end. A user creates a program with a scope, starts a scan from the dashboard, a worker finds subdomains, the API validates and stores them, and the dashboard shows the results with a "new since last scan" marker.

**First milestone:** insert one job manually, run the worker, and see subdomains appear in the database.

---

## Not in the MVP

- DNS, HTTP probing, port checks, Nuclei
- Scheduled scans
- Charts and notifications
- Multi-user roles
- Audit log beyond basic job fields

Each of these is a separate small step after the MVP works.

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

**subdomains**
- id
- program_id
- hostname
- sources (`TEXT[]`)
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

- [ ] Worker token auth (header check, separate from user login)
- [ ] `GET /jobs/next`: return one pending job and mark it `running` (use `FOR UPDATE SKIP LOCKED`)
- [ ] `POST /jobs/{id}/results`:
  - check the job exists and is `running`
  - validate the payload with Pydantic
  - normalize hostnames (lowercase, strip `*.` and trailing dots)
  - check each result against the program scope and drop anything outside it
  - upsert subdomains (`INSERT ... ON CONFLICT DO UPDATE`), set `first_seen` or `last_seen`
  - mark the job `done` and store summary counts
  - run the write steps in one transaction
  - return `{ "status": "ok", "new": N, "updated": N, "dropped": N }`
- [ ] `POST /jobs/{id}/fail`: mark the job `failed` and store the error message
- [ ] Re-queue jobs stuck in `running` for too long

### Dashboard endpoints

- [ ] `GET /programs`
- [ ] `POST /programs` (name and scope)
- [ ] `POST /jobs` (create a scan job)
- [ ] `GET /jobs` and `GET /jobs/{id}`
- [ ] `GET /programs/{id}/subdomains` with a "new since last scan" filter
- [ ] Basic login: a single admin user from an environment variable

### Configuration

| Variable | Purpose |
| --- | --- |
| `DATABASE_URL` | Postgres connection string |
| `WORKER_TOKEN` | Shared secret for worker auth |
| Admin credentials | Single admin login for the dashboard |

---

## 3. Worker (Python)

- [ ] Read `API_URL` and `WORKER_TOKEN` from environment variables
- [ ] Main loop: poll `/jobs/next`, sleep when there is nothing, back off on errors
- [ ] Run subfinder and crt.sh, each with a timeout
- [ ] Light cleaning: lowercase, strip `*.` and trailing dots, dedupe within the run
- [ ] Tag each result with its source and job ID
- [ ] Post results with the raw tool output
- [ ] On failure, post to `/jobs/{id}/fail` with the error
- [ ] Retry with backoff on network errors so results are not lost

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

- [ ] `.gitignore` in the root covers `.env`, `reference/`, `.venv/`, `node_modules/`, `.next/`
- [ ] No secrets committed (`WORKER_TOKEN`, database URL)
- [ ] Scope is enforced in the API, never trusted from the worker
- [ ] Worker runs on a machine you control
- [ ] Dashboard is behind a login

---

## Build order

1. Schema and `seed.py`
2. `GET /jobs/next` and `POST /jobs/{id}/results`, tested with curl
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
