# SurfaceX deployment — Render + Vercel + Neon + worker on your PC

Production shape:

| Component | Where | Notes |
| --- | --- | --- |
| API | Render web service (`render.yaml`) | FastAPI behind Render's HTTPS proxy |
| Dashboard | Vercel, root directory `dashboard/` (`dashboard/vercel.json`) | Next.js; browser only ever talks to its own origin |
| Database | Neon Postgres | Pooled string for the API, direct string for migrations |
| Worker | Owner's PC | Outbound-only polling; runs `dnsx` / `httpx` / `naabu` locally |

```
Browser ──▶ Vercel dashboard ──server-side rewrite──▶ Render API ──▶ Neon (pooled)
Worker (PC) ──────────────────────── outbound HTTPS ──▶ Render API
```

The browser never sees the worker token or the database URL. The worker
never sees database credentials. The API is the only thing that talks to
Neon, and only the API enforces scope.

## Portfolio demo mode

For a public, recruiter-facing deployment with **sample data only**, set:

- Render API: `PUBLIC_DEMO_MODE=true`
- Vercel dashboard (Production): `NEXT_PUBLIC_PUBLIC_DEMO_MODE=true` —
  this is a build-time flag, so set it **before** deploying/redeploying.

The result: `/` serves an (intentionally near-empty) landing page, and the
whole panel — Programs, Data, Queue, Jobs — is clickable with no login.
Worker-token auth is **not** weakened: worker endpoints still require
`WORKER_TOKEN`, and no worker needs to run for the demo. Anyone can create
programs/jobs through the public panel, so only ever enable this on a
database that contains the fake seed data and nothing real.

Seed the sample data (6 programs — Ford, Tesla, SoundCloud, Netflix,
Proton VPN, Spotify — with hosts, services, TLS, ports, jobs and change
events) from your PC against the deployment database:

```sql
-- Neon SQL editor (direct connection), or psql:
TRUNCATE programs RESTART IDENTITY CASCADE;
```

```powershell
cd api
.\.venv\Scripts\python.exe db\seed_mock.py
```

To go private again: set both flags to `false`, redeploy/rebuild, and the
login gate returns. No code change involved.

## CORS (`CORS_ALLOWED_ORIGINS`)

The API (FastAPI/Starlette) reads `CORS_ALLOWED_ORIGINS` from its
environment (`api/`.env locally, Render env vars in production): a
comma-separated list of **exact** origins — scheme + host + port, e.g.
`http://localhost:3000,https://surfacex-demo.vercel.app`.

- Missing or empty = **deny by default**: no cross-origin browser request
  is allowed. There is no `*` fallback.
- Entries are trimmed, empty entries ignored, and a trailing slash is
  stripped. A default port (`:80` http / `:443` https) is normalized away.
- `*`, wildcard hosts (`*.vercel.app`), regex-shaped values, missing
  scheme, paths, query strings/fragments, userinfo and bad ports are
  **startup errors** with a clear message — fix the env value and redeploy.
- Allowed: methods `GET, POST, PUT, DELETE, HEAD, OPTIONS` (only
  `GET, HEAD, OPTIONS` while `DEMO_MODE` is on), header `Content-Type`
  (plus the CORS-safelisted headers browsers always may send),
  `Access-Control-Max-Age: 600`. Credentials are **off**: the dashboard
  browser only calls the same-origin `/api/backend` rewrite, so the
  session cookie travels first-party through Vercel and never
  cross-origin to the API.
- Vercel **preview URLs are not covered** unless you add each preview
  origin explicitly. Preview deployments should normally point at a
  non-production placeholder API anyway (see Vercel section below).
- Requests without an `Origin` header (curl, the worker, server-side
  calls) are unaffected. CORS is not a security control for non-browser
  clients — worker routes always require the worker token.

Note: the normal dashboard path is browser → Vercel `/api/backend/*`
rewrite → API (server-side), so **CORS does not apply to those calls at
all**. This allowlist only governs direct cross-origin browser → API
calls (e.g. a future standalone frontend origin).

First-deploy sequence:

1. Deploy the API with a placeholder origin:
   `CORS_ALLOWED_ORIGINS=http://localhost:3000`.
2. Deploy the dashboard on Vercel and copy its production URL.
3. Set `CORS_ALLOWED_ORIGINS` to that exact URL (no trailing slash) in
   the Render env settings and redeploy the API.
4. Test from the live dashboard, then confirm a request from another
   origin gets no CORS headers, e.g.
   `curl -i -H "Origin: https://evil.example" https://<api>/health`
   (no `Access-Control-Allow-Origin` header) while the same request with
   the production origin echoes that exact origin.

## Security audit summary

Already in place before the deployment-hardening pass:

- Router-level default-deny auth: dashboard router requires the admin
  session, worker router requires `x-worker-token`; `secrets.compare_digest`
  for worker token and admin credentials; login rate-limited (5 failures /
  5 min / IP); session cookie HttpOnly + SameSite=Lax.
- Worker/API separation and scope enforcement server-side; ports stage
  double-gated (`ports_authorized` + worker `PORTS_ENABLED=false` default).
- Search values are always bound parameters (`%s`); sort columns are a
  whitelist; CSV cells escape formula prefixes (`= + - @`).
- No `dangerouslySetInnerHTML`, no `NEXT_PUBLIC_*` variables, no listening
  socket in the worker, no screenshot/banner code paths exist.
- Secrets scan: no Neon host, token, or `.env` file in tracked files or in
  git history (116 commits searched). Only placeholder examples committed.

Fixed in the hardening pass (see git log `chore(security)` / `chore(deploy)`):

- Security headers + CSP on the API and dashboard, HSTS, `X-Frame-Options`.
- Request body size limit (413) and ingest/string/array caps.
- Env-driven CORS allowlist (`CORS_ALLOWED_ORIGINS`): exact origins only,
  deny-by-default, wildcard/malformed entries rejected at startup, no
  credentialed CORS (see “CORS” below).
- Interactive API docs (`/docs`, `/openapi.json`) off unless
  `API_DOCS_ENABLED=true` (local development only).
- Session cookie capped at 7 days; Secure flag on in production.
- CSV export rate-limited per client (10/hour) on top of the row cap.
- DB pool: prepared statements disabled (safe behind Neon's transaction
  pooler) and checkout validated with retry/backoff so the first request
  after Neon auto-suspends recovers instead of failing.
- Lease/heartbeat timing for internet workers: 120s lease, 30s heartbeat —
  three dropped heartbeats never lose a job.
- Dashboard: `noindex` metadata + `robots.txt` disallow-all.
- Dependency audits: API and worker runtime requirements clean; dashboard
  `bun audit` clean after `bun audit fix` (dev-tooling transitive fixes).

Manual items only the owner can do are listed at the end.

## Environment variables

### Render — API service

Set in the Render dashboard (or via `render.yaml`). Secret = never commit,
never share, never put in dashboard/browser env.

| Variable | Default | Secret | Notes |
| --- | --- | --- | --- |
| `DATABASE_URL` | — (required) | **Yes** | **Pooled** Neon string: `-pooler` host, `sslmode=require`. Least-privilege role string preferred (see Neon below). |
| `WORKER_TOKEN` | — (required) | **Yes** | Long random (`openssl rand -hex 32`). Same value in the worker's `.env`. Reads at API startup. |
| `SESSION_SECRET` | — (required) | **Yes** | Signs the dashboard session cookie. Rotating logs everyone out. |
| `ADMIN_USERNAME` | — | No | Single dashboard login. |
| `ADMIN_PASSWORD` | — | **Yes** | Single dashboard password. Change from any default before deploy. |
| `SESSION_COOKIE_SECURE` | `false` | No | **`true` in production** (HTTPS). |
| `CORS_ALLOWED_ORIGINS` | empty = deny all cross-origin | No | Comma-separated exact origins (scheme + host + port), e.g. `http://localhost:3000,https://surfacex.vercel.app`. Trailing slash is stripped; `*`, wildcards and malformed entries fail startup. See “CORS” below. |
| `TRUST_PROXY_HEADERS` | `false` | No | `true` on Render only (scheme/client IP from proxy headers). Never on a directly exposed API. |
| `API_DOCS_ENABLED` | `false` | No | `true` locally only; exposes `/docs` + `/openapi.json`. |
| `MAX_REQUEST_BODY_BYTES` | `33554432` (32 MiB) | No | Requests larger than this get 413. |
| `JOB_LEASE_SECONDS` | `120` | No | Claimed-job lease; worker heartbeats renew it. |
| `STUCK_JOB_TIMEOUT_SECONDS` | `1800` | No | Legacy fallback for pre-lease jobs only. |
| `MAX_JOB_ATTEMPTS` | `3` | No | Claims before a stuck job is marked failed. |
| `HTTP_DNS_RECENCY_DAYS` | `30` | No | HTTP stage only probes hosts resolved this recently. |
| `PORTS_RECENCY_DAYS` | `14` | No | Skip IPs port-scanned this recently at the same profile. |
| `CHANGE_EVENT_RETENTION_DAYS` | `90` | No | Change events older than this are deleted opportunistically. |
| `EXPORT_MAX_ROWS` | `50000` | No | CSV export hard row cap (checked before streaming). |
| `DB_POOL_MIN_SIZE` / `DB_POOL_MAX_SIZE` / `DB_POOL_TIMEOUT_SECONDS` | `1` / `10` / `30` | No | Pool tuning; leave defaults on Render free. |
| `PUBLIC_DEMO_MODE` | `false` | No | `true` only for the sample-data portfolio deployment (see above). |
| `DEMO_MODE` | `false` | No | **Keep `false` in production.** `true` enables a second demo login. |
| `DEMO_USERNAME` / `DEMO_PASSWORD` | empty | **Yes** if used | Only relevant locally with `DEMO_MODE=true`. |

Render plan caveat: on the free plan the service sleeps when idle. The
first request after sleep is slow (cold start). The health check is
`GET /health` (configured in `render.yaml`); a sleeping API still answers
the worker's claim attempts eventually, and the worker backs off and
retries (see Worker below) instead of failing jobs.

### Vercel — Dashboard

Project root directory: `dashboard/`. Settings → Environment Variables:

| Variable | Required | Secret | Notes |
| --- | --- | --- | --- |
| `API_URL` | Yes (production) | No | Server-side only (read by `next.config.ts` rewrites). `https://<your-service>.onrender.com`. Never rename to `NEXT_PUBLIC_*`; the browser only calls `/api/backend/*` on the Vercel origin. |
| `NODE_ENV` | auto | No | Set by Vercel; enables the dev-only CSP allowances locally, never in production. |
| `NEXT_PUBLIC_PUBLIC_DEMO_MODE` | `false` | No | `true` for the portfolio demo (build-time; redeploy after setting). Pairs with `PUBLIC_DEMO_MODE=true` on the API. Carries no secret. |

Preview deployments: do **not** point previews at the production API.
Either enable Vercel Deployment Protection for Preview deployments
(Project Settings → Deployment Protection), or set the Preview-scoped
`API_URL` to a placeholder/localhost so a preview can never reach real
data — ideally both. Point previews at a separate throwaway API/database
if you want preview data at all.

### Neon — database connection strings

| String | Used by | Notes |
| --- | --- | --- |
| Pooled (`...-pooler...`) | Render `DATABASE_URL` | Transaction pooling. Prepared statements are disabled in the API pool for compatibility; `FOR UPDATE SKIP LOCKED` claim and transactions are safe because they run inside one pooled transaction. |
| Direct (no `-pooler`) | Migrations only | `python db/migrate.py` from your PC. Never put this in Render. |

Least-privilege API role (recommended): create a role in the Neon console
(Roles → New Role), then run these grants as the owner over a direct
connection / SQL editor, substituting your database name:

```sql
GRANT USAGE ON SCHEMA public TO surfacex_api;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO surfacex_api;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO surfacex_api;
ALTER DEFAULT PRIVILEGES IN SCHEMA public
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO surfacex_api;
ALTER DEFAULT PRIVILEGES IN SCHEMA public
  GRANT USAGE, SELECT ON SEQUENCES TO surfacex_api;
REVOKE INSERT, UPDATE, DELETE ON public.schema_migrations FROM surfacex_api;
```

The API runtime never runs DDL, so it needs no CREATE/ownership rights;
migrations keep using the owner role. Use the `surfacex_api` role's pooled
string as Render's `DATABASE_URL`.

Backups: in the Neon console confirm point-in-time recovery/backup
retention for your plan (Project → Settings) and note the restore window.
If it is short, also schedule a periodic dump from your PC with the
**direct** string to private storage outside the repo, e.g.
`pg_dump --format=custom --no-owner --file=surfacex-backup.dump "<DIRECT_DATABASE_URL>"`,
and test-restoring it once. Restore from PITR creates a new branch/project;
`pg_restore --clean --if-exists -d "<DIRECT_DATABASE_URL>" surfacex-backup.dump`
rebuilds into an existing database.

### Worker — owner's PC (`worker/.env`, git-ignored)

Required: `API_URL` (the Render HTTPS URL; the worker refuses plain HTTP
except localhost), `WORKER_TOKEN` (same value as the API), tool paths.
Copy `worker/.env.example` and fill it in. Safety-relevant defaults —
do not raise them to compensate for slow scans:

- `PORTS_ENABLED=false` (global ports kill-switch, default off)
- `NAABU_RATE=200`, `NAABU_THREADS=25`, `NAABU_TIMEOUT_MS=1000`, connect scan `NAABU_SCAN_TYPE=c`
- `HTTPX_RATE_LIMIT=150`, `HTTPX_THREADS=50`, per-request timeout 10s, ports `80,443`
- `DNSX_RATE_LIMIT=200`, `DNSX_THREADS=100`
- Source politeness: `SOURCE_DELAY_SECONDS=2`, per-source byte caps

Lease/heartbeat over the internet: API `JOB_LEASE_SECONDS=120`; worker
`JOB_HEARTBEAT_INTERVAL_SECONDS=30` (alias `JOB_HEARTBEAT_SECONDS=30`).
The API also suggests lease/3 on claim; the worker uses the more frequent
of the two. Three missed heartbeats still leave the lease valid. On a
lost lease (409/404) the worker stops renewing and its results post is
rejected by the API — the job is reclaimed and re-run idempotently.

All other worker tuning variables keep the defaults documented in the
README *Configuration* table and `worker/.env.example` (sources
`ENABLED_SOURCES`, `SOURCE_*`, `WAYBACK_MAX_BYTES`, `CRTSH_*`, optional
`CHAOS_API_KEY` / `VIRUSTOTAL_API_KEY` / `VIRUSTOTAL_LIMIT`, `SUBFINDER_*`,
`DNSX_*`, `HTTPX_*`, `NAABU_*`, `API_TIMEOUT_SECONDS`, `RETRY_*`,
`ERROR_BACKOFF_SECONDS`, `LOG_LEVEL`, `POLL_INTERVAL_SECONDS`).

Tool versions: `httpx` is version-checked at startup (>= 1.6.0, and it
must be ProjectDiscovery's, not Python's `httpx` package — set
`HTTPX_BIN` to a full path if in doubt). Pin the exact `dnsx` / `httpx` /
`naabu` / `subfinder` builds you install, record their `-version` output
in your own runbook, and upgrade one at a time. `subfinder` is pinned to
v2.17.0 in `worker/WORKER.md`.

## Step-by-step: first deploy

1. **Neon**: create the project; note pooled + direct strings; confirm
   PITR/backup settings; optionally create the `surfacex_api` role + grants.
2. **Migrations** (direct string, from your PC, before first API start):
   ```powershell
   cd api
   $env:DATABASE_URL = "<DIRECT_DATABASE_URL>"
   .\.venv\Scripts\python.exe db\migrate.py
   ```
   (bash: `DATABASE_URL="<DIRECT_DATABASE_URL>" python db/migrate.py`.)
   Migrations are tracked in `schema_migrations`, additive and idempotent;
   they never run automatically on requests or deploys.
3. **Render**: import the repo, or apply `render.yaml`. Set the manual
   env vars: pooled `DATABASE_URL`, `ADMIN_USERNAME`, `ADMIN_PASSWORD`,
   and `CORS_ALLOWED_ORIGINS` (your Vercel production domain once known).
   `WORKER_TOKEN` / `SESSION_SECRET` are generated by the blueprint —
   copy the token into the worker's `.env` afterwards. Confirm the health
   check path is `/health` and the service responds there.
4. **Vercel**: import the repo with root directory `dashboard/`, set
   production `API_URL=https://<render-service>.onrender.com`, deploy.
   Set preview `API_URL` (if any) to a non-production placeholder and/or
   enable Deployment Protection for previews.
5. **Login**: open the Vercel URL — you should be redirected to `/login`.
   Log in with the Render `ADMIN_*` credentials. No data loads before login.
6. **Worker**: on your PC, create `worker/.venv`, install
   `requirements.txt` + `requirements-dev.txt`, install/pin the external
   tools, copy `worker/.env.example` to `worker/.env` with the Render
   `API_URL` and `WORKER_TOKEN`. Sync the PC clock first
   (`w32tm /resync` on Windows) — lease expiry depends on it.
   Smoke test one job: queue a small program from the dashboard, then
   `.\.venv\Scripts\python.exe main.py --once` in `worker/`.
7. **Run as a service** (Windows Task Scheduler, adjust paths):

   ```powershell
   $dir = 'C:\path\to\surfacex\worker'
   $action = New-ScheduledTaskAction -Execute "$dir\.venv\Scripts\python.exe" -Argument 'main.py' -WorkingDirectory $dir
   $trigger = New-ScheduledTaskTrigger -AtLogon
   $settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -StartWhenAvailable -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit (New-TimeSpan -Seconds 0)
   Register-ScheduledTask -TaskName 'surfacex-worker' -Action $action -Trigger $trigger -Settings $settings
   ```

   The worker is outbound-only (no listening port). Ctrl+C / SIGTERM
   finishes the current job before exiting; a hard kill mid-job is safe —
   the lease expires and the job is re-run without duplicates. Note the
   poll loop keeps a free Render API awake while it runs; on a paid/always-on
   plan that is a non-issue. Scans originate from your home IP: keep the
   conservative rate defaults — targets may rate-limit/block a home IP,
   and heavy stages can saturate a home connection.

## Rotating secrets

- **Worker token**: generate a new random value, set it in Render
  (`WORKER_TOKEN`) and in `worker/.env`, restart/redeploy the API (it
  reads env at startup), restart the worker. Old value stops working
  immediately; jobs are unaffected (lease ids are per-claim).
- **Admin password**: change `ADMIN_PASSWORD` in Render and redeploy/
  restart. Existing sessions stay valid (they are signed with
  `SESSION_SECRET`, not the password) until they expire or you rotate
  the session secret too.
- **Session secret**: change `SESSION_SECRET` in Render and redeploy.
  All dashboard sessions are invalidated at once.
- **Database password / API role**: reset in the Neon console (or rotate
  the `surfacex_api` role password), update Render's pooled
  `DATABASE_URL`, and use the direct owner string only for migrations.
- **Demo password**: only exists locally; keep `DEMO_MODE=false` online.

## Rollback and restore

- **Render**: Dashboard → service → Deploys → roll back to the previous
  deploy. **Vercel**: Deployments → promote the previous deployment.
  Code rollbacks are safe against the current schema: migrations are
  additive (new nullable columns/indexes), and older code ignores them.
- **Database**: migrations are forward-only by design. Fix forward with a
  new migration rather than editing an applied one. For data-level
  recovery use Neon's point-in-time restore, or `pg_restore` from your
  periodic dump (above).

## If it's not working

- **First request very slow / worker says API unreachable**: Render free
  service was asleep and is waking; the worker backs off (up to 60s) and
  retries by itself. Check the Render service is not crashed (logs/health).
- **CORS errors in the browser console**: `CORS_ALLOWED_ORIGINS` must be the
  exact Vercel origin (no trailing slash). Remember the normal app path
  uses the same-origin Vercel rewrite, so persistent CORS errors usually
  mean `API_URL` on Vercel points at the wrong service.
- **401 from worker endpoints**: `WORKER_TOKEN` differs between Render
  and `worker/.env` (or the API was not restarted after rotation).
- **401 on every dashboard page**: not logged in, session expired (7-day
  cap), or `SESSION_COOKIE_SECURE=true` while the dashboard is served
  over plain HTTP. Check the login itself works (`POST /auth/login`).
- **Neon looks suspended / first query slow**: expected after idle; the
  API pool validates and retries checkout. Persistent failures mean the
  pooled `DATABASE_URL` or role password is wrong.
- **`lease lost` warnings in the worker log**: the API was unreachable
  longer than the 120s lease, or another worker claimed the job. The job
  re-runs safely; check API/Neon health and the PC clock (`w32tm /query /status`).
- **Ports job says blocked**: read which gate — `ports_authorized=false`
  (program settings) or `PORTS_ENABLED=false` (worker `.env`). Both must
  be on, deliberately.
- **HTTP job completes with zero results**: usually DNS has not run yet
  ("run DNS first") or resolutions aged out of `HTTP_DNS_RECENCY_DAYS`.
- **`httpx` stage says binary unavailable**: `HTTPX_BIN` resolves to
  Python's unrelated `httpx` command or an old ProjectDiscovery build;
  point it at the full path to the pinned binary.

## Manual steps only the owner can do

Render dashboard:

- [ ] Set pooled `DATABASE_URL` (least-privilege role), `ADMIN_*`,
      `CORS_ALLOWED_ORIGINS`; confirm `SESSION_COOKIE_SECURE=true`,
      `DEMO_MODE=false`; copy the generated `WORKER_TOKEN` into the
      worker's `.env` (or set all three secrets yourself).
- [ ] Confirm the plan and sleep behaviour you accept; check logs once
      after deploy for pool/database readiness lines.

Vercel dashboard:

- [ ] Set production `API_URL`; set preview `API_URL` to a non-production
      placeholder (or a separate empty database) and/or enable Deployment
      Protection for Preview deployments.
- [ ] Confirm the production domain that goes into Render's
      `CORS_ALLOWED_ORIGINS` (exact origin, no trailing slash).

Neon dashboard:

- [ ] Confirm backups / point-in-time recovery window for your plan and
      write it down; set a calendar reminder for the periodic `pg_dump`
      if the window is short.
- [ ] Create the `surfacex_api` least-privilege role, apply the grants
      above, and use its pooled string for Render.
- [ ] Rotate any credential that was ever pasted into chat, tickets, or
      screenshots — including the values used during development.
