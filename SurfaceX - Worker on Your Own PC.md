SurfaceX - Worker on Your Own PC
Status: planned, not implemented. Audience: the coding agent that implements it. Read worker/WORKER.md first. This file replaces "Wake-on-Demand Worker via GitHub Actions". It only adds the deployment and run behaviour; it does not change the worker’s API contract.
1. Decision and what changes
The worker runs on the owner’s own Windows PC. The API stays where it is (Render free tier or any host). Nothing runs on GitHub.
Earlier design (GitHub Actions)
Now (own PC)
Reason
API sends repository_dispatch to GitHub
Removed. The API never contacts the worker
No GitHub token, no dispatch code, nothing to leak
Workflow starts a runner per job
The worker is started on the PC (by hand, by Task Scheduler, or as a poll loop)
The owner controls the machine
Workflow waits for /health with curl
The worker waits for /health itself in --drain mode
Same cold-start cover, no CI needed
Secrets in GitHub (API_URL, WORKER_TOKEN)
A local worker/.env file, never committed
Secrets stay on the PC
Public-repo log privacy concerns
Logs stay on the PC
Domains are not published anywhere
The trust model is unchanged. The worker is outbound-only: it pulls work from the API with WORKER_TOKEN. The PC opens no inbound port, and the API stays authoritative for scope, dedupe, and storage.
2. Flow
1.  Admin sends POST /jobs. The API inserts the job (queued), commits, and returns 201. If the API was asleep, this request wakes it.
2.  The worker is started on the PC (see section 6). In --drain mode it first waits until GET /health on the API answers, which covers the API cold start.
3.  It claims jobs with GET /worker/jobs/next until the API answers 204, runs each job, and posts results. Every call is inbound traffic for the API, so the API stays awake during the scan.
4.  The worker exits. The PC does nothing until the next start.
If the PC is off or asleep, jobs simply stay queued and are picked up at the next run.
3. Non-negotiables
• No new API endpoints, no dispatch code, no GitHub token anywhere.
• WORKER_TOKEN lives only in worker/.env on the PC and in the API environment. Never commit it, never log it. worker/.env must be in .gitignore.
• No new dependencies: the worker stays on requests.
• The worker opens no listening port and has no web server.
• Do not touch anything in the API outside what this file lists. Only change what is asked.
4. Commit 1: prerequisite fixes in api/routers/dashboard.py
Both were found in review and matter more once jobs trigger real runs.
4.1 Invalid domain must not fall back to scope[0]
Replace the domain handling in create_job:
if payload.domain:
    domain = normalize_hostname(payload.domain)
    if domain is None:
        raise HTTPException(status_code=400, detail='invalid domain')
else:
    domain = scope[0]
if not in_scope(domain, scope):
    raise HTTPException(
        status_code=400, detail='domain is not in the program scope'
    )
4.2 No duplicate active jobs for the same program and domain
Preferred: a partial unique index, so concurrent requests cannot race.
CREATE UNIQUE INDEX IF NOT EXISTS jobs_one_active_per_domain
    ON jobs (program_id, domain)
    WHERE status IN ('queued', 'running');
Catch psycopg.errors.UniqueViolation around the insert and return 409 with the detail "a job for this domain is already queued or running". Confirm the exact status names in schema.sql before writing the index. Add the index to schema.sql and note how to apply it to the existing Neon database.
5. Commit 2: --drain in the worker
Add one flag to worker/main.py. Default mode and --once stay exactly as in WORKER.md.
• python main.py --drain first waits for the API, then claims and processes jobs back to back until the API answers 204, then exits 0. No idle sleep.
• Wait for the API: poll GET API_URL/health every 10 seconds until it answers 200, for at most WAIT_API_SECONDS. If it never answers, log it and exit 2.
• It reuses the same single-iteration function as the poll loop and --once. Do not duplicate job logic.
• It stops claiming new jobs after MAX_JOBS_PER_RUN jobs or MAX_RUN_SECONDS seconds, logs why, and exits 0. Remaining jobs wait for the next start.
• If the API becomes unreachable after the client’s retries are used up, log it and exit 2.
• Missing API_URL or WORKER_TOKEN exits 1 at startup (existing fail-fast rule).
• SIGINT (Ctrl+C) and SIGTERM finish the current job, then exit, as in WORKER.md.
• The job log line is unchanged.
Variable
Default
Purpose
MAX_JOBS_PER_RUN
10
Cap on jobs per --drain run
MAX_RUN_SECONDS
1500
Stop claiming new jobs after this long
WAIT_API_SECONDS
180
How long --drain waits for /health before giving up
Confirm GET /health exists on the API, needs no admin session, and returns 200 with no data in the body (for example {"status": "ok"}). Add it only if it is missing.
6. Commit 3: running it on the PC
There are three ways to run the worker. The owner picks one; all use the same code.
Mode
Command
When to use
Effect on a sleeping API
Manual
python main.py --drain
After creating a job, or for testing
API wakes on your request, then sleeps again after the scan
Scheduled
Windows Task Scheduler runs --drain every 10 minutes
Hands-off, PC usually on
API only wakes when a run finds the health check or jobs; the owner’s POST /jobs also wakes it
Poll loop
python main.py (default) left running in a terminal
Active scanning sessions
Polling is constant inbound traffic, so the API never sleeps while it runs
On Render’s free tier, a constantly polling worker keeps the API awake all month. A scheduled --drain avoids that, at the cost of a delay of up to one interval before a job starts.
6.1 Setup on Windows
1.  Create the virtual environment and install requirements in worker/.
2.  Copy worker/.env.example to worker/.env and fill in API_URL, WORKER_TOKEN, and ENABLED_SOURCES. The worker must read this file at startup, the same env-first-then-file way as the API settings.
3.  Run python main.py --drain once by hand to confirm it works.
4.  Optional: register the scheduled task (PowerShell):
$dir = 'C:\path\to\surfacex\worker'
$action = New-ScheduledTaskAction -Execute "$dir\.venv\Scripts\python.exe" -Argument 'main.py --drain' -WorkingDirectory $dir
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes 10)
$settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes 45)
Register-ScheduledTask -TaskName 'surfacex-worker' -Action $action -Trigger $trigger -Settings $settings
MultipleInstances IgnoreNew is the equivalent of the old concurrency rule: a new start is skipped while a run is still active. Check the task’s behaviour in the Task Scheduler UI after registering it, since options differ between Windows versions.
5.  Add the exact steps to the worker README. Do not commit the task registration with real paths.
6.2 PC hygiene
• The PC’s own IP address is what free sources see. Keep the politeness settings from the sources guide; do not raise rates.
• Do not put worker/.env in cloud-synced or shared folders.
• If the PC sleeps mid-job, the job stays running and stuck-job recovery requeues it. Nothing else is needed.
7. Failure modes
Situation
What happens
Why it is acceptable
PC off or asleep
Jobs stay queued
They are claimed at the next run
API asleep when the worker starts
--drain retries /health until it answers
Covers the cold start
API never wakes within WAIT_API_SECONDS
Worker exits 2
The scheduled task retries at the next interval
API restarts mid-job
Worker’s client retries; otherwise the job stays running
Stuck-job recovery requeues it
Worker killed mid-job
Job stays running
Same recovery
Two starts overlap
The second is skipped by Task Scheduler, or it claims nothing (204)
Claiming is atomic in the API
A job becomes running when the worker claims it, so startup time does not count against it. STUCK_JOB_TIMEOUT_SECONDS must still exceed the worst-case job time from the formula in WORKER.md section 5, with margin.
8. Tests (no network)
Worker:
• --drain with a fake client: health answers, then three jobs and 204 processes exactly three and exits 0.
• --drain waits for health with an injected clock and sleep, and exits 2 after WAIT_API_SECONDS.
• --drain stops at MAX_JOBS_PER_RUN and at MAX_RUN_SECONDS (inject the clock).
• --drain exits 2 when the client reports the API unreachable.
• --once and the default loop behave as before.
API:
• create_job returns 400 for an invalid domain and 409 for a duplicate active job.
• No code path references GitHub or a dispatch setting.
9. Smoke test
1.  Local: create a job from the dashboard, run python main.py --drain. Expect the job to finish and exit code 0.
2.  Cold start: let the deployed API sleep, create a job, run --drain, and watch it wait for /health and then finish.
3.  Scheduled: register the task, create a job, wait for the next interval, and confirm the job becomes done.
4.  Failure drills: stop the API during the wait (expect exit 2 after WAIT_API_SECONDS), and close the PC lid mid-job (expect stuck-job recovery to requeue it).
10. Build milestones and commits
1.  fix(api): reject invalid job domain and duplicate active jobs
2.  feat(worker): add --drain mode with API wait
3.  docs(worker): document running the worker on a Windows PC
Keep each commit green and run both test suites before each one.
11. Out of scope
• GitHub Actions, repository_dispatch, or any wake-up signal from the API.
• Hosting the API on the PC (a separate decision).
• A paid always-on worker or a VPS.
• Multiple workers or per-job source selection.
• Installing subfinder (see the sources guide).
12. Acceptance checklist
[ ] Invalid domains return 400; a second active job for the same program and domain returns 409.
[ ] python main.py --drain waits for the API, processes the queue, and exits; caps work.
[ ] A cold API does not fail the run.
[ ] The scheduled task never runs two workers at once.
[ ] WORKER_TOKEN appears only in worker/.env and the API environment, never in logs or the repo.
[ ] No GitHub token, dispatch code, or workflow file exists.
[ ] Unit tests pass with no network.