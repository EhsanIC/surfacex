# SurfaceX Worker — Build Guide

Status: implemented (crt.sh only; more sources plug into the same registry).
Reference code: `worker/reference/Guard/` (gitignored, read-only, do not copy secrets).

Revision: incorporates the pre-build review: source-level suffix filtering,
multi-source result payload, partial stage support, defined API responses,
`params=` requests, hostname rules, source retries, response size caps,
SIGTERM, and test sleep injection.

Implementation: worker milestones landed after the API change in
`b025cb9`; see git history for the scaffold, source framework, stage/loop, and
docs commits. Tests live in `worker/tests/` and run without network access.

## 1. Goal

Build a small Python worker that polls the SurfaceX API for scan jobs, runs
subdomain sources, and posts the results back. The worker never touches
Postgres, never runs a web server, and never trusts its own scope check.

The source layer is the important part: adding subfinder, chaos, or wayback
later must be one new file plus one registry entry.

## 2. Non-negotiables

- The worker talks to the API over HTTPS only. No database credentials.
- `API_URL` must use `https://` unless the host is `localhost`, `127.0.0.1`,
  or `::1` (development). Refuse to start otherwise.
- The API is authoritative: it validates scope, dedupes, and stores.
- Sources are isolated modules. One source failing must not stop the others.
- Sources run sequentially with a delay, so we never hit all providers at once.
- Clean lightly: lowercase, strip `*.` and trailing dots, drop invalid hosts,
  dedupe, and tag each host with its source.
- Never commit `.env` or any reference API key.
- Never log the worker token, the `x-worker-token` header, or full auth headers.
- Scope filtering belongs to the API. Sources may drop obvious noise for their
  own provider (for example crt.sh SANs from unrelated domains); the shared
  cleaning step stays scope-free.

## 3. Guard reference mapping

| Guard | SurfaceX worker |
| --- | --- |
| `enum/guard_subfinder.py`, `guard_crtsh.py`, ... | `sources/<name>.py` (fetch only) |
| `enum/guard_enum_all.py` | `sources/runner.py` + `stages/subdomains.py` |
| `database/db.py` upserts | `client.py` -> `POST /worker/jobs/{id}/results` |
| `config.py` | `config.py` (environment only) |
| `log/logger.py` | stdlib `logging` to stdout |
| `app.py`, `programs/`, `http/`, `ns/`, `nuclei/` | out of scope for now |

Do not port the zsh/curl command wrappers. Use `requests` and Python
`subprocess` (or a source-specific client) instead.

## 4. Target layout

```text
worker/
  main.py                # poll loop, --once, SIGINT/SIGTERM
  config.py              # env loader, settings, API_URL validation
  logging_setup.py       # stdlib logging setup
  client.py              # API client with retry/backoff
  cleaning.py            # hostname cleaning, source merging, in_domain()
  sources/
    __init__.py          # registry + enabled_sources()
    base.py              # Source protocol + SourceResult + SourceError
    runner.py            # sequential queue with delay/timeout
    crtsh.py             # the only v1 source
  stages/
    __init__.py          # SUPPORTED_STAGES
    subdomains.py        # run sources, merge, build the payload
  tests/
    test_cleaning.py
    test_crtsh.py
    test_runner.py
    test_subdomains_stage.py
    test_client.py
    test_main.py
  requirements.txt       # requests
  requirements-dev.txt   # pytest
  pytest.ini             # pythonpath = ., testpaths = tests
  .env.example
```

## 5. Job flow

1. `GET /worker/jobs/next` with `x-worker-token`.
2. `204` -> sleep `POLL_INTERVAL_SECONDS`.
3. Connection error, timeout, `429`, or `5xx` -> back off and retry.
4. Job returned. Compare `job["stages"]` with `SUPPORTED_STAGES`.
5. If no requested stage is supported -> `POST /worker/jobs/{id}/fail`.
6. Run the supported stages (v1: `subdomains`). Unsupported requested stages
   are listed under `raw.unsupported_stages`; the job still completes.
7. Sources run one at a time, with `SOURCE_DELAY_SECONDS` between them and
   `SOURCE_TIMEOUT_SECONDS` per attempt.
8. Clean and merge results.
9. `POST /worker/jobs/{id}/results`.
10. If every source failed -> `POST /worker/jobs/{id}/fail`.
11. Unexpected failure -> `POST /worker/jobs/{id}/fail`.
12. If `/fail` itself fails (for example `404`, job already requeued), log it
    and continue. The API's stuck-job recovery will handle the job.

The job `scope` is informational. The worker may use it for logging, but the
API enforces it and drops out-of-scope hosts.

## 6. API contract

Only these endpoints are used:

| Method | Path | Success | Notes |
| --- | --- | --- | --- |
| `GET` | `/worker/jobs/next` | `200` job / `204` none | Auth header required |
| `POST` | `/worker/jobs/{id}/results` | `200` | `409` if job is not running |
| `POST` | `/worker/jobs/{id}/fail` | `200` | `404` if job is not running |

`GET /worker/jobs/next` has a side effect: it claims the job. The current API
already does this safely with `FOR UPDATE SKIP LOCKED` in
`api/routers/worker.py`. Keep it for v1; `POST /worker/jobs/claim` is the
preferred future shape (see 6.2).

Job shape:

```json
{
  "id": 12,
  "program_id": 3,
  "domain": "example.com",
  "stages": ["subdomains"],
  "scope": ["example.com"]
}
```

Results body. One entry per hostname, with all sources that found it:

```json
{
  "stages_ran": ["subdomains"],
  "subdomains": [
    {"hostname": "www.example.com", "sources": ["crtsh", "wayback"]}
  ],
  "raw": {
    "domain": "example.com",
    "requested_stages": ["subdomains", "dns"],
    "unsupported_stages": ["dns"],
    "sources": {
      "crtsh": {
        "status": "ok",
        "count": 12,
        "dropped": 3,
        "duration_ms": 950,
        "error": null
      }
    }
  }
}
```

`count` is the number of hosts kept for that source; `dropped` is the number
of provider results removed by the source's own noise filter. A failed source
uses `status: "error"`, `count: 0`, and the error text.

`/results` 200 response:

```json
{"status": "ok", "found": 12, "new": 9, "updated": 3, "dropped": 0}
```

`/fail` body:

```json
{"error": "all sources failed: crtsh: HTTP 502 from crt.sh"}
```

`/fail` 200 response:

```json
{"status": "failed", "id": 12}
```

The API truncates stored errors to 2000 characters.

### 6.1 API changes required for this payload

The worker sends `sources: list[str]`; the current API accepts `source: str`.
Before the worker posts results, make this small API change:

- `api/schemas/worker.py`: replace `SubdomainIn.source` with
  `sources: list[str] = Field(default_factory=lambda: ["unknown"])`.
- `api/routers/worker.py`: when grouping the payload, merge every source:
  `by_host.setdefault(host, set()).update(clean_source(s) for s in item.sources)`.
- Batch the upsert in one `INSERT ... SELECT` over `jsonb_to_recordset`; do not
  loop one INSERT per host. A large domain can return thousands of names.
- On conflict, union the stored array with the incoming one
  (`subdomains.sources || EXCLUDED.sources`, de-duplicated). A later scan from
  a different source must not replace the earlier sources.
- Update `api/tests/test_worker.py` payloads to use `sources` arrays, and add
  tests for the source union and a large batch.
- No migration: `subdomains.sources` is already `TEXT[]`.

This is the only API contract change needed for v1. It should ship before or
with the worker's results code.

### 6.2 Follow-ups (not v1)

- `POST /worker/jobs/claim` instead of `GET /next`; the current claim is
  already safe, but POST better expresses the side effect. Add
  `Cache-Control: no-store` to the response if the GET stays.
- Request-body size limit on `/results` (the API currently has none).
- Per-job source selection and rate limits in the job payload.

## 7. Source framework

```python
# sources/base.py
from dataclasses import dataclass, field
from typing import Protocol


class SourceError(Exception):
    """A source could not produce results (HTTP, timeout, parse, size)."""


@dataclass
class FetchResult:
    hosts: list[str] = field(default_factory=list)
    dropped: int = 0          # source-level noise removed (e.g. unrelated SANs)


class Source(Protocol):
    name: str

    def fetch(self, domain: str, *, timeout: float) -> FetchResult:
        """Return hostnames plus how many provider results were filtered."""


@dataclass
class SourceResult:
    name: str
    hosts: list[str] = field(default_factory=list)
    dropped: int = 0
    error: str | None = None
    duration_ms: int = 0
```

```python
# sources/__init__.py
from .crtsh import CrtshSource


def _crtsh(options: dict) -> CrtshSource:
    return CrtshSource(
        base_url=options.get("crtsh_base_url", "https://crt.sh"),
        max_bytes=options.get("crtsh_max_bytes", 20 * 1024 * 1024),
        retry_attempts=options.get("source_retry_attempts", 1),
        sleep=options.get("sleep", time.sleep),
    )


SOURCES = {"crtsh": _crtsh}  # factory: name -> source instance


def enabled_sources(names: list[str], **options) -> list:
    missing = [name for name in names if name not in SOURCES]
    if missing:
        raise ValueError(f"unknown source(s): {', '.join(missing)}")
    return [SOURCES[name](options) for name in names]
```

```python
# sources/runner.py
import time

from .base import SourceResult


def run_sources(
    domain, sources, *, timeout, delay, sleep=time.sleep
) -> list[SourceResult]:
    results = []
    for index, source in enumerate(sources):
        if index:
            sleep(delay)  # pace the queue; never hit providers together
        started = time.monotonic()
        try:
            fetched = source.fetch(domain, timeout=timeout)
            hosts = fetched.hosts
            dropped = fetched.dropped
            error = None
        except Exception as exc:  # one source must not stop the rest
            hosts = []
            dropped = 0
            error = f"{type(exc).__name__}: {exc}"
        elapsed = int((time.monotonic() - started) * 1000)
        results.append(SourceResult(source.name, hosts, dropped, error, elapsed))
    return results
```

`sleep` is injected so tests never wait for real delays.

To add a source:

1. Create `sources/<name>.py` with a class exposing `name` and `fetch`.
2. Add a factory to `SOURCES` in `sources/__init__.py` (one line plus a small
   factory when the source has its own settings).
3. Add the name to `ENABLED_SOURCES` when it should run.
4. Add a parser test with a fixture.

Keep the runner sequential for v1. If parallel execution is needed later,
replace the loop with a small pool plus a semaphore; the source interface stays
the same.

## 8. crt.sh source

- Base URL from `CRTSH_BASE_URL` (default `https://crt.sh`), so tests and the
  failure smoke run can point it elsewhere.
- Request with encoded params, never string formatting:

```python
response = session.get(
    base_url.rstrip("/") + "/",
    params={"q": f"%.{domain}", "output": "json"},
    timeout=timeout,
    stream=True,
    headers={"User-Agent": "surfacex-worker/0.1"},
)
```

- `raise_for_status()` before reading the body.
- Read with `iter_content`, aborting once `CRTSH_MAX_BYTES` is exceeded.
  crt.sh can return tens of MB for large domains.
- Parse each entry's `name_value`, split on newlines, then run the normal
  cleaning rules.
- **Noise filter inside the source:** keep only `host == domain` or
  `host.endswith("." + domain)`. crt.sh certificates list every SAN, including
  unrelated domains. Count removed hosts as `dropped`.
- Retry once (`SOURCE_RETRY_ATTEMPTS`, default 1 extra attempt) on connection
  errors, timeouts, `429`, and `5xx`, with a short delay. crt.sh returns
  `502`/`504` often; with only one source, one blip should not fail the job.
- Raise `SourceError` with a clear message on HTTP failure, timeout, non-JSON
  output, or size cap. The runner records it and the other sources still run.
- No API key required.

`requests` `timeout=` is a per-socket-operation timeout, not a wall-clock
limit. That is acceptable for crt.sh in v1. Future subprocess sources need a
hard wall-clock timeout (for example `subprocess.run(timeout=...)` or a
`concurrent.futures` wrapper).

## 9. Cleaning

Define "valid hostname" explicitly:

- lowercase ASCII only; strip whitespace;
- strip one leading `*.` and trailing dots;
- total length 1..253; each label 1..63;
- labels use `a-z`, `0-9`, `_`, `-`; no leading or trailing hyphen;
- no `*` after the leading wildcard is stripped;
- at least two labels (must contain a dot);
- reject empty labels (`..`), spaces, and other punctuation;
- accept ASCII punycode (`xn--`) as-is; drop raw Unicode/IDN in v1
  (no IDNA conversion).

`cleaning.py` should:

- apply those rules and count invalid hosts;
- dedupe hostnames;
- group sources per hostname (`dict[str, set[str]]`);
- return hosts sorted with their sorted source lists;
- expose `in_domain(host, domain)` for sources to use as a noise filter;
- never apply program scope. That stays in the API.

## 10. Subdomain stage

`stages/__init__.py` defines `SUPPORTED_STAGES = {"subdomains"}`.

`stages/subdomains.py` should:

1. Call `run_sources(..., sleep=sleep)`.
2. Treat a source with `error is None` as successful, including one that
   legitimately returned zero hosts.
3. If no source succeeded, raise `AllSourcesFailed`; `main.py` turns it into
   `/fail`.
4. Merge hosts and source tags; send `sources` arrays in the payload.
5. Return `stages_ran=["subdomains"]`, the subdomain list, and the `raw`
   summary (including `unsupported_stages` when the job asked for more).

When a job requests both supported and unsupported stages, run the supported
ones and complete the job. Fail only when **none** of the requested stages are
supported. `raw.unsupported_stages` is stored, but the dashboard does not show
it yet; v1 accepts that gap.

## 11. Main loop

```text
python main.py          # run forever
python main.py --once   # claim at most one job, then exit (manual testing)
```

- Read `API_URL` and `WORKER_TOKEN` at startup and fail fast if missing.
- Validate `API_URL` (HTTPS, or localhost for development).
- Resolve `ENABLED_SOURCES` once at startup; unknown names are fatal.
- `--once` skips the idle sleep so it can be used in smoke tests.
- Handle `SIGINT` and `SIGTERM`: finish the current job, post its result, then
  exit. Do not abandon a running job without posting. Docker's default stop
  timeout is 10 seconds, shorter than a job; if the container is SIGKILLed
  anyway, the API's stuck-job recovery requeues it.
- Inject `sleep` into the loop for tests (`run_forever(..., sleep=time.sleep)`).
- Log one line per job: id, domain, source counts, API counts, duration.
- Never log the token or auth headers.

## 12. Configuration

`worker/.env` is gitignored. `worker/.env.example` is committed.

| Variable | Default | Purpose |
| --- | --- | --- |
| `API_URL` | required | API base URL; HTTPS unless localhost |
| `WORKER_TOKEN` | required | Same value as `api/.env`; never logged |
| `ENABLED_SOURCES` | `crtsh` | Comma-separated source names |
| `POLL_INTERVAL_SECONDS` | `5` | Idle sleep |
| `SOURCE_DELAY_SECONDS` | `2` | Gap between sources |
| `SOURCE_TIMEOUT_SECONDS` | `60` | Per-source attempt timeout |
| `SOURCE_RETRY_ATTEMPTS` | `1` | Extra attempts inside a source |
| `CRTSH_BASE_URL` | `https://crt.sh` | Override for tests/failure drills |
| `CRTSH_MAX_BYTES` | `20971520` | Abort larger crt.sh responses (20 MiB) |
| `API_TIMEOUT_SECONDS` | `30` | API request timeout |
| `RETRY_ATTEMPTS` | `3` | Total API attempts per request |
| `RETRY_MAX_SECONDS` | `30` | Cap for one backoff sleep |
| `ERROR_BACKOFF_SECONDS` | `5` | Start of loop-level backoff |
| `LOG_LEVEL` | `INFO` | Stdout logging level |

Use the same env-first-then-file loader pattern as `api/db/settings.py`
(CRLF-safe). No `python-dotenv` dependency is needed.

The API's `STUCK_JOB_TIMEOUT_SECONDS` must exceed the worst-case job time:

```text
sources x (timeout x (1 + source retries) + delay) + API calls + margin
```

For v1, crt.sh is 60 seconds with one retry, so the worst case is about
`2 x 60s + delays + API calls = 122s`, well below the API default of 1800
seconds. Keep the formula when adding slower sources.

## 13. Errors, retries, recovery

- Retry API calls on connection errors, timeouts, `429`, and `5xx`.
- Do not retry `400`, `401`, `404`, `409`, or `422`.
- On `429`, honor `Retry-After` (seconds or HTTP date), capped by
  `RETRY_MAX_SECONDS`.
- Otherwise use exponential backoff with jitter, capped by
  `RETRY_MAX_SECONDS`; do not busy-loop.
- On `409` from `/results`, log "job no longer running for this worker" and
  continue. This covers both a retry that actually succeeded and a stuck-job
  requeue that another worker claimed; either way this worker is done.
- On `404` from `/fail`, log "job is no longer running" and continue.
- A failed `/results` that cannot be retried leaves the job `running`; the API
  requeues it after `STUCK_JOB_TIMEOUT_SECONDS`.
- Keep the token out of every log line and exception message.

## 14. Tests (unit, fakes, no network)

- `test_cleaning.py` — normalization, wildcards, trailing dots, label length,
  253-character limit, underscores, hyphen edges, punycode vs Unicode,
  `in_domain`, source merging and ordering.
- `test_crtsh.py` — saved JSON fixture, unrelated SANs filtered, wildcard
  entries, duplicate names, malformed JSON, size cap, one retry on `502`,
  params encoding.
- `test_runner.py` — sources run in order, never overlap, delay applied via the
  injected `sleep`, one failure isolated from the others.
- `test_subdomains_stage.py` — `sources` arrays, `raw` summary,
  `unsupported_stages`, all-sources-failed raises.
- `test_client.py` — token header, `204` vs `200`, retries on `5xx` and
  connection errors, `Retry-After`, no retry on `401`/`409`, no token in logs.
- `test_main.py` — one iteration for success, partial, unsupported-only fail,
  and all-sources-fail paths, with fake client, fake stage, and fake sleep.

No test may call crt.sh, the API, or a real subprocess, and no test may sleep
for real.

## 15. Local setup

```powershell
cd worker
uv pip install --python .venv\Scripts\python.exe -r requirements.txt -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest
```

`worker/.venv` already exists (Python 3.14). The repository's copy has
`requests` and `pytest` installed, and the command above is safe to re-run.

## 16. Smoke test

> The login below uses the development credentials `admin` / `admin`.
> **Dev-only.** Change `ADMIN_PASSWORD` before any deployment.

1. Start the API from `api/`:

```powershell
.\.venv\Scripts\python.exe -m uvicorn main:app --reload
```

2. Log in and create a program + job:

```powershell
curl.exe -c cookies.txt -X POST http://localhost:8000/auth/login `
  -H "Content-Type: application/json" `
  -d '{\"username\":\"admin\",\"password\":\"admin\"}'

curl.exe -b cookies.txt -X POST http://localhost:8000/programs `
  -H "Content-Type: application/json" `
  -d '{\"name\":\"Demo\",\"scope\":[\"example.com\"]}'

curl.exe -b cookies.txt -X POST http://localhost:8000/jobs `
  -H "Content-Type: application/json" `
  -d '{\"program_id\":1}'
```

3. Create `worker/.env` with `API_URL=http://localhost:8000` and the
   `WORKER_TOKEN` from `api/.env`.
4. Run one cycle:

```powershell
cd worker
.\.venv\Scripts\python.exe main.py --once
```

5. Check the result:

```powershell
curl.exe -b ..\cookies.txt http://localhost:8000/jobs
curl.exe -b ..\cookies.txt "http://localhost:8000/programs/1/subdomains?new=true"
```

Expected: the job is `done`; subdomains are tagged `crtsh`; the newest hosts
show `is_new: true`.

6. Failure path. Queue another job, then force crt.sh to fail:

```powershell
$env:CRTSH_BASE_URL='http://127.0.0.1:9'
.\.venv\Scripts\python.exe main.py --once
Remove-Item Env:CRTSH_BASE_URL
```

Expected: the job is `failed` with an error naming crt.sh.

## 17. Build milestones and commits

1. `feat(api): accept multiple sources per subdomain`
   (the prerequisite from 6.1; tests updated)
2. `feat(worker): scaffold config, logging, and API client`
3. `feat(worker): add source framework and crt.sh`
4. `feat(worker): add subdomain stage and main loop`
5. `test(worker): cover cleaning, sources, runner, client, and loop`
6. `docs(worker): document setup, sources, and env vars`

Keep each commit green. Run the full worker suite before each commit.

## 18. Docs to update

- Root `README.md`: worker setup and env table.
- `ARCHITECTURE.md`: worker module map, source interface, and the
  multi-source `sources` payload.
- `MVP.md`: tick the worker checklist items that ship.
- This file: change status from planned to implemented and note how to add a
  source.

## 19. Out of scope for v1

- subfinder and other binaries; DNS, HTTP, ports, nuclei.
- Direct database access.
- A web UI or Flask app in the worker.
- Per-job source selection from the API.
- Parallel source execution.
- File-based logging.
- `POST /worker/jobs/claim`, API request size limits, and IDN conversion
  (documented as follow-ups).

## 20. Acceptance checklist

- [x] `GET /worker/jobs/next` is polled with the worker token.
- [x] `204` sleeps; network errors back off with jitter.
- [x] `API_URL` must be HTTPS unless localhost.
- [x] The token never appears in logs or error messages.
- [x] crt.sh runs with a timeout, retries once, and streams with a size cap.
- [x] Unrelated crt.sh SANs are filtered inside the source.
- [x] Results are cleaned, deduped, and sent as `sources` arrays.
- [x] One failing source does not stop another.
- [x] All sources failing marks the job failed.
- [x] Unsupported stages are reported, not silently dropped; only an
      all-unsupported job fails.
- [x] `--once` completes one job and exits; SIGTERM finishes the current job.
- [x] Unit tests pass without network, real binaries, or real sleeps.
- [x] `.env` is ignored and `.env.example` is committed.
- [x] No reference secrets appear anywhere in the worker.
