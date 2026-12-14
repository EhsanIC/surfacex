# SurfaceX Worker — Build Guide

Status: implemented (nine source modules; the code default is still `crtsh`).
Reference code: `worker/reference/Guard/` (gitignored, read-only, do not copy secrets).

Revision: incorporates the pre-build review: source-level suffix filtering,
multi-source result payload, partial stage support, defined API responses,
`params=` requests, hostname rules, source retries, response size caps,
SIGTERM, and test sleep injection.

Implementation: worker milestones landed after the API change in
`b025cb9`; see git history for the scaffold, source framework, stage/loop,
source modules, and docs commits. Tests live in `worker/tests/` and run without
network access, real binaries, or API keys.

## 1. Goal

Build a small Python worker that polls the SurfaceX API for scan jobs, runs
subdomain sources, and posts the results back. The worker never touches
Postgres, never runs a web server, and never trusts its own scope check.

The source layer is the important part: adding a source is one new file plus
one registry entry. Keyless HTTP sources, optional keyed sources, and the local
subfinder binary all use the same interface.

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
| `database/db.py` upserts (`Subdomains`) | `client.py` -> `POST /worker/jobs/{id}/results` |
| `config.py` | `config.py` (environment only) |
| `log/logger.py` | stdlib `logging` to stdout |
| `ns/guard_ns*.py` | `dnsx.py` + `stages/dns.py`: validated hostnames on stdin, `dnsx -auto-wildcard -json`; not TCP |
| `http/guard_http*.py` | `httpx_runner.py` + `stages/http.py`: probes 80/443 on DNS-resolved hosts; stores status, title, tech, headers, url, final_url, favicon, body hash |
| _(new in SurfaceX)_ | `naabu_runner.py` + `stages/ports.py`: connect-scans unique eligible IPs at the program's port profile; CDN IPs limited to 80/443 |
| `database/db.py` models (`LiveSubdomains`, `http`) | `http_services` keyed by host+port, with stale/wildcard flags |
| `nuclei/guard_nuclei_all.py` | future vulnerability stage; reads stored HTTP URLs |
| `app.py`, `programs/` | API/dashboard read models, not worker |
| `guard.sh` | manual pipeline order; not ported |

Guard has no port scanner: `--ports 443` is a single-port HTTP probe, and
liveness is DNS, not TCP. The SurfaceX Ports stage is new. Guard's c99 manual
JSON import, DNS brute force, and Telegram alerts are post-MVP extras, not v1
worker scope. See `ARCHITECTURE.md#guard-reference-baseline` and
`ARCHITECTURE.md#extra-stages-and-integrations-post-mvp`.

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
  dnsx.py                # dnsx subprocess runner, JSONL parser, DnsxError
  httpx_runner.py        # httpx subprocess runner, JSONL parser, binary check
  naabu_runner.py        # naabu subprocess runner, JSONL parser, binary check
  resolvers.txt          # default dnsx resolver list
  sources/
    __init__.py          # registry + build_sources()/enabled_sources()
    base.py              # Source protocol + FetchResult + SourceError
    http.py              # shared User-Agent, retry, timeout, byte-cap helper
    runner.py            # sequential queue with delay/timeout
    subdomaincenter.py
    anubis.py
    hackertarget.py
    certspotter.py
    wayback.py
    chaos.py             # optional, needs CHAOS_API_KEY
    virustotal.py        # optional, needs VIRUSTOTAL_API_KEY
    subfinder.py         # optional local binary
    crtsh.py
  stages/
    __init__.py          # SUPPORTED_STAGES
    subdomains.py        # run sources, merge, build the payload
    dns.py               # resolve stored hosts, build the dns payload
    ports.py             # scan eligible IPs with naabu, build the ports payload
    http.py              # probe resolved hosts, build the http payload
  tests/
    test_cleaning.py
    test_http.py
    test_crtsh.py
    test_subdomaincenter.py
    test_anubis.py
    test_hackertarget.py
    test_certspotter.py
    test_wayback.py
    test_chaos.py
    test_virustotal.py
    test_subfinder.py
    test_sources_registry.py
    test_runner.py
    test_subdomains_stage.py
    test_dnsx.py
    test_dns_stage.py
    test_httpx_runner.py
    test_http_stage.py
    test_naabu_runner.py
    test_ports_stage.py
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
6. Run the single supported stage (`subdomains`, `dns` or `http`). Unsupported
   requested stages are listed under `raw.unsupported_stages`; the job still
   completes. For `dns`, fetch stored hostnames with
   `GET /worker/jobs/{id}/hostnames` and resolve them; see 10b.
7. For `subdomains`, sources run one at a time, with `SOURCE_DELAY_SECONDS`
   between them.
   `SOURCE_TIMEOUT_SECONDS` is the timeout passed by the runner; each HTTP
   source caps it (for example 15s for light APIs, 30s for Wayback) and
   enforces a byte cap. Subfinder uses its own hard subprocess timeout.
8. Clean and merge results. Optional sources whose keys are missing are
   recorded as `skipped` with a reason, not treated as crashes.
9. `POST /worker/jobs/{id}/results`.
10. If every source failed or was skipped -> `POST /worker/jobs/{id}/fail`.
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
| `GET` | `/worker/jobs/{id}/hostnames` | `200` | Stored hostnames for a running DNS job; `409` if not running |
| `POST` | `/worker/jobs/{id}/heartbeat` | `200` | Renew the claimed job's lease (`{worker_id}` from the claim); `409` if another worker owns it, `404` if not running |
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
      },
      "chaos": {
        "status": "skipped",
        "count": 0,
        "dropped": 0,
        "duration_ms": 0,
        "error": "no api key"
      }
    },
    "skipped_sources": {"chaos": "no api key"}
  }
}
```

`count` is the number of hosts kept for that source; `dropped` is the number
of provider results removed by the source's own noise filter. A failed source
uses `status: "error"`, `count: 0`, and the error text. A source that is
enabled but not usable (for example a missing API key, or subfinder not being
installed) is skipped with a warning and recorded under `raw.skipped_sources`;
it does not stop the other sources.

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

### 6.1 API prerequisite (shipped)

The worker sends `sources: list[str]`. The API change landed in `b025cb9`:

- `api/schemas/worker.py`: `SubdomainIn.sources` is a list.
- `api/routers/worker.py`: every source in the payload is merged per host.
- The upsert is one batched `INSERT ... SELECT` over `jsonb_to_recordset`, not
  one INSERT per host.
- On conflict, the stored array is unioned with the incoming one, so a later
  scan from a different source never replaces the earlier sources.
- `api/tests/test_worker.py` covers source unions and large batches.
- No migration was needed: `subdomains.sources` is already `TEXT[]`.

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


class SourceNotConfigured(Exception):
    """An optional source is enabled but a required setting is missing."""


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
from dataclasses import dataclass, field

from .base import SourceNotConfigured


@dataclass
class SourceSelection:
    sources: list = field(default_factory=list)
    skipped: dict[str, str] = field(default_factory=dict)


SOURCES = {
    "subdomaincenter": _subdomaincenter,
    "anubis": _anubis,
    "hackertarget": _hackertarget,
    "certspotter": _certspotter,
    "wayback": _wayback,
    "chaos": _chaos,            # raises SourceNotConfigured without a key
    "virustotal": _virustotal,  # raises SourceNotConfigured without a key
    "subfinder": _subfinder,
    "crtsh": _crtsh,
}


def build_sources(names: list[str], **options) -> SourceSelection:
    missing = [name for name in names if name not in SOURCES]
    if missing:
        raise ValueError(f"unknown source(s): {', '.join(missing)}")

    selection = SourceSelection()
    for name in names:
        try:
            selection.sources.append(SOURCES[name](options))
        except SourceNotConfigured as exc:
            selection.skipped[name] = str(exc)
    return selection
```

Unknown names are fatal. A missing optional key is not fatal: the source is
skipped and the reason is recorded in `raw.skipped_sources`.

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

## 8. Source catalogue

Run order is the order in `ENABLED_SOURCES`. Keep light HTTP sources first,
subfinder next, and crt.sh last. The code default remains `crtsh`; the full
keyless list belongs in `.env` only after its tests pass and one manual run
succeeds.

| Registry name | Endpoint / method | Auth | Response |
| --- | --- | --- | --- |
| `subdomaincenter` | `GET https://api.subdomain.center/?domain=...` | none | JSON array of strings |
| `anubis` | `GET https://anubisdb.com/anubis/subdomains/<domain>` | none | JSON array of strings |
| `hackertarget` | `GET https://api.hackertarget.com/hostsearch/?q=...` | none | text `host,ip` |
| `certspotter` | `GET https://api.certspotter.com/v1/issuances?...` | none | JSON `dns_names`, first page |
| `wayback` | `GET https://web.archive.org/cdx/search/cdx?...` | none | one URL per line |
| `chaos` | `GET https://dns.projectdiscovery.io/dns/<domain>/subdomains` | `CHAOS_API_KEY` | JSON `subdomains` (relative labels) |
| `virustotal` | `GET https://www.virustotal.com/api/v3/domains/<domain>/subdomains` | `VIRUSTOTAL_API_KEY` | JSON `data[].id`, first page |
| `subfinder` | local executable | none | one host per line on stdout |
| `crtsh` | `GET https://crt.sh/?q=%.<domain>&output=json` | none | JSON |

### 8.1 Shared HTTP helper

`sources/http.py` owns the politeness rules:

- one `User-Agent: surfacex-worker/0.1`;
- encoded `params=`, never query string formatting;
- streaming body with a byte cap (`SOURCE_MAX_BYTES`, or a source override);
- at most one retry, only on timeout, connection error, `429`, or `5xx`;
- `SourceError` for HTTP, connection, and size failures.

Sources keep parsing in a pure `parse(payload)` function, then call
`cleaning.filter_hosts(...)` to lowercase, strip wildcards and trailing dots,
dedupe, sort, and drop unrelated names. That filter is noise reduction only;
the API still enforces program scope.

### 8.2 Keyless HTTP sources

- **subdomaincenter / anubis** — JSON arrays. Any other shape is an error.
- **hackertarget** — split each line at the first comma. A body starting with
  `error`, containing `API count exceeded`, or containing HTML is a source
  error, because quota failures arrive with HTTP 200.
- **certspotter** — flatten every `dns_names` entry. Wildcards are stripped by
  the shared filter. Only the first page is read.
- **wayback** — one archived URL per line; use `urlsplit(line).hostname` so
  ports and `user@` are removed. This source gets a larger 20 MiB cap.

### 8.3 Optional keyed sources

`chaos` sends `Authorization: <CHAOS_API_KEY>` and joins relative labels with
the requested domain. `virustotal` sends `x-apikey: <VIRUSTOTAL_API_KEY>` and
reads only the first page (`VIRUSTOTAL_LIMIT`, default 40). Both:

- raise `SourceNotConfigured("no api key")` when the key is missing;
- are then skipped with a warning and recorded in `raw.skipped_sources`;
- must never log the key or include it in an error message.

A job fails only when every source fails or is skipped.

### 8.4 Subfinder

Subfinder is optional and is never enabled by default. Use an argument list,
never a shell string:

```python
args = [
    settings.subfinder_bin, "-d", domain, "-all", "-silent",
    "-t", "10", "-timeout", "15", "-max-time", "1", "-rl", "8",
]
proc = subprocess.run(
    args, capture_output=True, text=True,
    timeout=settings.subfinder_timeout,
)
```

- Validate the domain with `cleaning.normalize_hostname` first, so a value such
  as `-evil.com` can never be read as a flag.
- Hard timeout: `SUBFINDER_TIMEOUT_SECONDS` (default 90). `-max-time` is in
  minutes and must stay below the hard limit.
- Read stdout only. Non-zero exit is an error with the last 200 characters of
  stderr. A missing binary raises a clean "not installed or not on PATH" error.
- Tests inject a fake runner; no test needs a real binary.
- Pinned Windows release: **subfinder v2.17.0** (`subfinder_2.17.0_windows_amd64.zip`).
  Verify the release checksum, extract `subfinder.exe`, then set
  `SUBFINDER_BIN` or add the folder to `PATH`.

### 8.5 crt.sh

- Base URL from `CRTSH_BASE_URL` (default `https://crt.sh`), so tests and the
  failure smoke run can point it elsewhere.
- Request encoded params: `{"q": f"%.{domain}", "output": "json"}`.
- Abort once `CRTSH_MAX_BYTES` is exceeded (default 20 MiB). crt.sh can return
  tens of MB for large domains.
- Parse each entry's `name_value`, split on newlines, then use the shared
  suffix filter. Certificates routinely list unrelated SANs.
- Retry through the shared helper on connection errors, timeouts, `429`, and
  `5xx`. crt.sh returns `502`/`504` often.
- No API key required.

`requests` `timeout=` is a per-socket-operation timeout, not a wall-clock
limit. That is acceptable for HTTP sources in v1. The subprocess source uses a
hard `subprocess.run(timeout=...)` instead.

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

`stages/__init__.py` defines `SUPPORTED_STAGES = {"subdomains", "dns", "ports", "http"}`. A job
runs exactly one of them; the queue chooses which.

`stages/subdomains.py` should:

1. Call `run_sources(..., sleep=sleep)`.
2. Treat a source with `error is None` as successful, including one that
   legitimately returned zero hosts.
3. If no source ran successfully (every source failed or was skipped), raise
   `AllSourcesFailed`; `main.py` turns it into `/fail`.
4. Merge hosts and source tags; send `sources` arrays in the payload.
5. Return `stages_ran=["subdomains"]`, the subdomain list, and the `raw`
   summary.

Discovery never queues a DNS job. To resolve hostnames, queue a separate job
with the `dns` stage from the dashboard's Queue page.

## 10b. DNS stage

`main.py` builds one `DnsxRunner` per DNS job and calls
`stages/dns.py:run(domain, hostnames, runner)`.

1. Fetch hostnames with `GET /worker/jobs/{id}/hostnames`.
2. `DnsxRunner.resolve` validates every name with `normalize_hostname`,
   rejects option-like names (leading `-`), drops out-of-domain names, and
   sends the rest on stdin.
3. Args are a list, never a shell string:
   `dnsx -l - -a -aaaa -cname -resp -rcode noerror,nxdomain -json -silent
   -auto-wildcard -r <resolvers> -t <threads> -rl <rate> -retry <retry>`.
   No `-d`, no `-wd`. `-rcode` makes dnsx emit NXDOMAIN hosts as JSON lines
   carrying a `status_code` field (older dnsx builds without the JSON rcode
   fix drop them; absent output then maps to `error` below, fail-safe).
4. Any valid JSONL line without an NXDOMAIN/error `status_code` means the
   host resolved, even without A/AAAA/CNAME. A `NXDOMAIN` status_code is
   emitted with `dns_status="nxdomain"` and `resolved=false`; any other
   explicit status code is `dns_status="error"`. Hosts missing from the
   output are emitted as `resolved=false` with `dns_status="error"` —
   absence is inconclusive, never proof of NXDOMAIN.
5. Emit exactly one entry per accepted hostname (with its `dns_status`) so
   the API can set `dns_checked_at` for every checked host and only flip
   `resolved` on `resolved`/`nxdomain` entries.
6. On `DnsxError`, return `dns=[]` and
   `raw={"dns": {"status": "error", "error": ...}}`. The job still completes;
   no host's `dns_checked_at`, `ips`, `cname`, or `last_resolved_at` changes.

## 10c. Ports stage

`main.py` builds one `NaabuRunner` per ports job and calls
`stages/ports.py:run(domain, ips, profile, runner, enabled=...)`.

1. **Global gate first.** While `PORTS_ENABLED` is false (the default), the
   stage returns `ports=[]` with `raw.ports.status="blocked"` and a message
   naming the switch — no targets are fetched and nothing is scanned. The
   API completes the job with that message and lets a chain continue to
   HTTP. (The per-program `ports_authorized` gate is the API's, at queue
   time and again at ingest.)
2. Fetch targets with `GET /worker/jobs/{id}/ips`: unique eligible IPs
   (resolved, in-scope, recency+profile aware, decided by the API) plus the
   program's `profile`. The worker does not re-decide eligibility.
3. `NaabuRunner.scan` canonicalizes/dedupes IPs, truncates past
   `NAABU_MAX_IPS`, writes them to a temp list file, and runs an argument
   list, never a shell string:
   `naabu -list <file> -top-ports <100|1000|full> -s <c|s> -c <threads>
   -rate <rate> -timeout <ms>ms -retries <n> -cdn -exclude-cdn -json
   -silent -nc -duc`.
   Connect scans (`-s c`) are the default — SYN needs raw-socket privileges.
   Naabu JSON lines carry `ip`, `port`, `protocol` (and CDN fields when
   `-cdn` attributes the IP). `-exclude-cdn` makes naabu itself limit CDN
   IPs to 80/443; the API filters again authoritatively.
4. A hard subprocess timeout returns whatever hits were parsed with
   `completed=false`: the API stores that positive evidence but records no
   IP checks and emits no events for a cut-short run.
5. Emit one entry per open port plus `raw.ports.checked_ips` = every IP
   actually scanned (including IPs with nothing open), so the API can
   maintain recency. On `NaabuError`, return `ports=[]` with
   `raw.ports.status="error"`; the job completes with the error, no IP
   counts as checked, and a chain stops.

## 10d. HTTP stage TLS grab

When `HTTPX_TLS_GRAB` is true **and** the claimed job carries
`tls_enabled=true` (the per-program flag from the API), the existing httpx
run adds `-tls-grab` — the leaf certificate comes from the handshake the
probe already made, so there is no separate TLS stage and no extra HTTP
requests. The parser maps the `tls` object (verified against httpx/tlsx
source: `subject_an` SANs, `subject_dn`, `issuer_dn`, `not_before`,
`not_after`, `fingerprint_hash.sha256`, `self_signed`, `mismatched`) into a
`TlsInfo` on the service; missing or malformed TLS data degrades to no
cert data and never fails the run. Screenshots (`-screenshot`) are not
used.

## 11. Main loop

```text
python main.py          # run forever
python main.py --once   # claim at most one job, then exit (manual testing)
```

- Read `API_URL` and `WORKER_TOKEN` at startup and fail fast if missing.
- Validate `API_URL` (HTTPS, or localhost for development).
- Resolve `ENABLED_SOURCES` once at startup; unknown names are fatal.
- `--once` skips the idle sleep so it can be used in smoke tests.
- While a job runs (stage + results/fail post), a daemon heartbeat thread renews its lease at the more frequent of the API's claim-time interval (lease/3) and `JOB_HEARTBEAT_INTERVAL_SECONDS`. A 409/404 stops renewing (the lease was lost); transient errors skip one tick. Jobs claimed from an older API without a `worker_id` simply run without heartbeats, as before.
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
| `ENABLED_SOURCES` | `crtsh` | Comma-separated source names; run order |
| `POLL_INTERVAL_SECONDS` | `5` | Idle sleep |
| `JOB_HEARTBEAT_INTERVAL_SECONDS` | `30` | Cap on lease-renewal frequency while a job runs (API suggests lease/3 on claim; more frequent wins; `JOB_HEARTBEAT_SECONDS` accepted as alias) |
| `SOURCE_DELAY_SECONDS` | `2` | Gap between sources |
| `SOURCE_TIMEOUT_SECONDS` | `60` | Default timeout passed to each source |
| `SOURCE_RETRY_ATTEMPTS` | `1` | Extra HTTP attempts inside a source |
| `SOURCE_MAX_BYTES` | `10485760` | Default response cap (10 MiB) |
| `WAYBACK_MAX_BYTES` | `20971520` | Wayback response cap (20 MiB) |
| `CHAOS_API_KEY` | empty | Optional; missing key skips chaos |
| `VIRUSTOTAL_API_KEY` | empty | Optional; missing key skips VirusTotal |
| `VIRUSTOTAL_LIMIT` | `40` | First-page size |
| `SUBFINDER_BIN` | `subfinder` | Name or full path to the executable |
| `SUBFINDER_TIMEOUT_SECONDS` | `90` | Hard subprocess timeout |
| `DNSX_BIN` | `dnsx` | Name or full path to the executable |
| `DNSX_THREADS` | `100` | dnsx worker threads |
| `DNSX_RATE_LIMIT` | `200` | dnsx queries per second |
| `DNSX_RETRY` | `2` | dnsx retries per name |
| `DNSX_TIMEOUT_SECONDS` | `120` | Hard dnsx subprocess timeout |
| `DNSX_RESOLVERS_FILE` | `resolvers.txt` | Resolver list, relative to `worker/` by default |
| `HTTPX_BIN` | `httpx` | ProjectDiscovery httpx; set a full path to avoid Python's `httpx` command |
| `HTTPX_TLS_GRAB` | `true` | Grab TLS certificates with `-tls-grab` during HTTP probes (also gated per program) |
| `HTTPX_PORTS` | `80,443` | Comma-separated ports to probe |
| `HTTPX_THREADS` | `50` | httpx worker threads |
| `HTTPX_RATE_LIMIT` | `150` | httpx requests per second |
| `HTTPX_TIMEOUT_SECONDS` | `10` | Per-request timeout |
| `HTTPX_MAX_RUNTIME_SECONDS` | `1800` | Hard ceiling for one HTTP stage run |
| `HTTPX_MAX_HOSTS` | `5000` | Hosts per run; extras are skipped and counted |
| `PORTS_ENABLED` | `false` | Global ports kill-switch; ports jobs complete as blocked while false |
| `NAABU_BIN` | `naabu` | ProjectDiscovery naabu executable |
| `NAABU_SCAN_TYPE` | `c` | `c` connect scan (default) or `s` SYN scan where privileged |
| `NAABU_RATE` | `200` | naabu packets/second |
| `NAABU_THREADS` | `25` | naabu general worker threads (`-c`) |
| `NAABU_TIMEOUT_MS` | `1000` | Per-port timeout in milliseconds |
| `NAABU_RETRIES` | `1` | naabu retries per port |
| `NAABU_MAX_RUNTIME_SECONDS` | `1800` | Hard ceiling for one ports run |
| `NAABU_MAX_IPS` | `5000` | IPs per run; extras are truncated and counted |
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

The full keyless list is about `15s x 4 + 30s + 60s` for one attempt of the
HTTP sources, doubled by `SOURCE_RETRY_ATTEMPTS=1`, plus 90s for subfinder and
six 2s delays: roughly **402s** worst case. With the two keyed sources enabled
as well it is still under **500s**, well below the API default of 1800 seconds.
Keep the formula when adding slower sources.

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
- `test_http.py` — User-Agent, params, extra auth headers, one retry on
  timeout/`429`/`5xx`, no retry on `4xx`, byte cap, and response closing.
- `test_crtsh.py` — saved JSON fixture, unrelated SANs filtered, wildcard
  entries, duplicate names, malformed JSON, size cap, one retry on `502`,
  params encoding.
- `test_subdomaincenter.py`, `test_anubis.py`, `test_hackertarget.py`,
  `test_certspotter.py`, `test_wayback.py`, `test_chaos.py`,
  `test_virustotal.py` — pure parsers, provider error text, malformed payloads,
  suffix filtering, and request parameters/auth headers.
- `test_subfinder.py` — exact argument list, injected runner, option-like
  domain rejection, timeout, non-zero exit, and missing binary.
- `test_dnsx.py` — JSONL A/AAAA/CNAME parsing, string and list CNAMEs,
  exact argument list (no `-d`/`-wd`), stdin, validation, and errors.
- `test_dns_stage.py` — one entry per input host, resolved/unresolved counts,
  and `DnsxError` producing an error summary with no entries.
- `test_sources_registry.py` — registry order, unknown names, missing-key
  skips, and subfinder being opt-in only.
- `test_runner.py` — sources run in order, never overlap, delay applied via the
  injected `sleep`, one failure isolated from the others.
- `test_subdomains_stage.py` — `sources` arrays, skipped sources in `raw`,
  `unsupported_stages`, and all-sources-failed raises.
- `test_client.py` — token header, `204` vs `200`, retries on `5xx` and
  connection errors, `Retry-After`, no retry on `401`/`409`, no token in logs.
- `test_main.py` — one iteration for success, partial, unsupported-only fail,
  and all-sources-fail paths, with fake client, fake stage, and fake sleep.

No test may call a provider, the API, or a real subprocess, and no test may
sleep for real.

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

Expected: the job is `done`; subdomains are tagged with the enabled sources
(`crtsh` with the code default); the newest hosts show `is_new: true`.

After the fixtures pass, enable the keyless sources in `worker/.env` and run
one manual job before trusting them in normal use. Add subfinder only after
the pinned binary is installed. Keyed sources stay off until their keys exist.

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
7. `feat(worker): add shared HTTP helper for sources`
8. `feat(worker): add subdomaincenter, anubis, hackertarget sources`
9. `feat(worker): add certspotter and wayback sources`
10. `feat(worker): add subfinder source`
11. `feat(worker): add chaos and virustotal sources (disabled without keys)`
12. `docs(worker): document sources, timing, and subfinder install`

Keep each commit green. Run the full worker suite before each commit.

## 18. Docs to update

- Root `README.md`: worker setup and env table.
- `ARCHITECTURE.md`: worker module map, source interface, and the
  multi-source `sources` payload.
- `MVP.md`: tick the worker checklist items that ship.
- This file: change status from planned to implemented and note how to add a
  source.

## 19. Out of scope for v1

- Core later stages: HTTP probing, ports, and nuclei.
- Extra post-MVP stages and integrations: DNS brute force with wildcard
  filtering, HTTP enrichment (favicon, headers, final URL, redirect chain),
  c99 manual import, and Telegram alerts. See `ARCHITECTURE.md`.
- The optional `crtsh_pg` source (needs the PostgreSQL client tools).
- `--drain`, health waiting, and Windows Task Scheduler setup: these are a
  separate deployment milestone, not part of the source batch.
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
- [x] Shared `sources/http.py` enforces User-Agent, one retry, and byte caps.
- [x] Five keyless HTTP sources ship with fixture tests.
- [x] Optional chaos and VirusTotal modules ship, disabled without keys.
- [x] Subfinder ships with an injected runner, hard timeout, and pinned v2.17.0.
- [x] crt.sh uses the shared helper and still runs last.
- [x] Unrelated provider names are filtered inside each source.
- [x] Results are cleaned, deduped, and sent as `sources` arrays.
- [x] One failing source does not stop another.
- [x] All sources failing or being skipped marks the job failed.
- [x] Unsupported stages are reported, not silently dropped; only an
      all-unsupported job fails.
- [x] `--once` completes one job and exits; SIGTERM finishes the current job.
- [x] Unit tests pass without network, real binaries, or real sleeps.
- [x] `.env` is ignored and `.env.example` is committed.
- [x] No reference secrets appear anywhere in the worker.
