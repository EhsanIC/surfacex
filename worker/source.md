SurfaceX - Worker Sources and Subfinder Guide (PC revision)
Status: planned, not implemented. Audience: the coding agent that implements it. This replaces the earlier "Subdomain Scanner - Tools, Sources and Docker Guide" and the previous revision of this guide. Read worker/WORKER.md first: every source here is a module under its source framework (sources/<name>.py plus one registry line). The worker runs on the owner’s own Windows PC, see "SurfaceX - Worker on Your Own PC". v1 ships only crtsh. Everything below is a later milestone unless it says otherwise.
1. What changed from the earlier guide
Earlier guide
Now
Reason
scan.sh with curl, jq, sed
One Python module per source using requests
WORKER.md forbids porting shell wrappers; Python is testable without a network and runs the same on Windows
Fake browser User-Agent
surfacex-worker/0.1
These are public passive APIs; disguising the client gains nothing and hides problems
Fail silently, skip the source
Failure recorded per source in raw; job fails only if every source fails
Matches the spec and keeps results explainable
Domain interpolated into the crt.sh SQL
Parameterized query
Avoids SQL injection by habit, not by luck
Subfinder -max-time 8 (minutes)
-max-time 1 plus a hard subprocess timeout
8 minutes would break the stuck-job timeout
subfinder@latest, alpine:3.20
Pinned versions
Reproducible builds
sed and grep cleaning
cleaning.py plus the suffix filter in each source
One tested implementation
Render free tier worker, then a GitHub Actions runner
The worker runs on the owner’s PC
Decision: the worker is local; no CI, no dispatch
Stealth profile
Politeness profile
The goal is not to get banned by free services, not to hide
2. Source catalogue
Recommended run order is light HTTP sources first, then subfinder, then the heaviest crt.sh source last.
Order
Registry name
Endpoint
Response
Notes
1
subdomaincenter
https://api.subdomain.center/ with params={'domain': domain}
JSON array of strings

2
anubis
https://anubisdb.com/anubis/subdomains/{domain}
JSON array of strings

3
hackertarget
https://api.hackertarget.com/hostsearch/ with params={'q': domain}
Text lines host,ip
Small free quota; over-quota text arrives with HTTP 200
4
certspotter
https://api.certspotter.com/v1/issuances with params={'domain': domain, 'include_subdomains': 'true', 'expand': 'dns_names'}
JSON list, each item has dns_names
Low unauthenticated rate limit; first page only
5
wayback
https://web.archive.org/cdx/search/cdx with params={'url': '*.' + domain, 'fl': 'original', 'collapse': 'urlkey', 'output': 'txt'}
One URL per line
Can be large; byte cap required
6
subfinder
local binary
one host per line on stdout
See section 5
7
crtsh
per WORKER.md section 8
JSON
The v1 source
optional
crtsh_pg
crt.sh:5432, user guest, database certwatch
text rows
Alternative to crtsh; never enable both. See section 4
Example full setting once everything exists (in worker/.env on the PC):
ENABLED_SOURCES=subdomaincenter,anubis,hackertarget,certspotter,wayback,subfinder,crtsh
Verify every endpoint and parameter against the provider’s current behaviour while implementing. These services change without notice, so each parser must fail loudly on a shape it does not recognise.
3. Rules every source follows
• A class with name and fetch(self, domain, *, timeout) -> FetchResult, exactly as in WORKER.md. Return raw hostnames in FetchResult.hosts and the number the source itself discarded in FetchResult.dropped.
• Apply the suffix filter inside the source: keep a host only if host == domain or host.endswith('.' + domain). This is noise reduction only. The API still enforces scope.
• Build requests with params=, never by formatting query strings into the URL. Path segments (anubis) must be percent-encoded with urllib.parse.quote(domain, safe='').
• Headers: User-Agent: surfacex-worker/0.1 only.
• Call raise_for_status(), use stream=True, and stop reading at a byte cap (SOURCE_MAX_BYTES, default 10 MB; wayback may use more). Exceeding the cap raises a clear error.
• Retry at most once, and only on timeout, 429, or 5xx. Put this in one shared helper, sources/http.py, not in every source.
• Never sleep inside a source. The runner paces the queue.
• Raise on unparseable output, on provider error text, and on quota messages. Returning an empty list with no error means the source ran and found nothing.
• Keep parsing in a pure function (parse(payload) -> list[str]) so tests run on saved fixtures without HTTP.
Shared helper and one source as the pattern:
# sources/http.py
import requests

USER_AGENT = 'surfacex-worker/0.1'
RETRY_STATUS = {429, 500, 502, 503, 504}


class SourceError(Exception):
    pass


def get_bytes(url, *, params=None, timeout, max_bytes, session=requests):
    last = None
    for attempt in range(2):
        try:
            resp = session.get(
                url,
                params=params,
                timeout=timeout,
                headers={'User-Agent': USER_AGENT},
                stream=True,
            )
            if resp.status_code in RETRY_STATUS and attempt == 0:
                last = SourceError(f'HTTP {resp.status_code} from {resp.url}')
                continue
            resp.raise_for_status()
            body = bytearray()
            for chunk in resp.iter_content(65536):
                body.extend(chunk)
                if len(body) > max_bytes:
                    raise SourceError(f'response larger than {max_bytes} bytes')
            return bytes(body)
        except (requests.Timeout, requests.ConnectionError) as exc:
            last = exc
    raise SourceError(f'request failed: {type(last).__name__}')
# sources/subdomaincenter.py
import json

from .base import FetchResult
from .http import SourceError, get_bytes


def parse(payload: bytes) -> list[str]:
    data = json.loads(payload)
    if not isinstance(data, list) or not all(isinstance(x, str) for x in data):
        raise SourceError('unexpected response shape')
    return data


class SubdomainCenterSource:
    name = 'subdomaincenter'

    def fetch(self, domain: str, *, timeout: float) -> FetchResult:
        body = get_bytes(
            'https://api.subdomain.center/',
            params={'domain': domain},
            timeout=min(timeout, 15),
            max_bytes=10_000_000,
        )
        hosts = [h.lower() for h in parse(body)]
        kept = [h for h in hosts if h == domain or h.endswith('.' + domain)]
        return FetchResult(hosts=kept, dropped=len(hosts) - len(kept))
If the final FetchResult shape in WORKER.md differs from this, follow WORKER.md.
4. Per-source notes
• anubis. Same pattern as subdomaincenter, JSON array of strings.
• hackertarget. Each line is host,ip; keep the part before the comma. A body that starts with error or contains API count exceeded is a failure: raise it, so the result reads error, not ok, 0 hosts.
• certspotter. For each issuance take every entry in dns_names, strip a leading *., then apply the filter. Only the first page is read; that is acceptable for v1 of this source.
• wayback. Each line is a URL. Parse with urllib.parse.urlsplit(line).hostname, which already removes ports and user@, and lowercases. Skip lines that fail to parse. Do not use cut -d/ -f1 style splitting: it leaves ports.
• crtsh (HTTP). As specified in WORKER.md section 8, with the one retry now living in sources/http.py.
• crtsh_pg (optional, later). Query the public crt.sh Postgres. Never put the domain into the SQL text. Preferred approach: call psql with an argument list (never shell=True) and feed the SQL on stdin with psql variables. psql is not installed on Windows by default, so this source needs the PostgreSQL client tools on PATH and must fail with a clear error if psql is missing.
QUERY = '''
SELECT DISTINCT lower(name_value)
FROM certificate_and_identities
WHERE plainto_tsquery('certwatch', :'domain') @@ identities(certificate)
  AND reverse(lower(name_value)) LIKE reverse(lower(:'pattern'));
'''

proc = subprocess.run(
    ['psql', '-h', 'crt.sh', '-p', '5432', '-U', 'guest', 'certwatch',
     '-t', '-A', '-v', f'domain={domain}', '-v', f'pattern=%.{domain}', '-f', '-'],
    input=QUERY, capture_output=True, text=True, timeout=timeout,
)
This query came from the earlier guide and from Guard. Test it against a real domain before trusting it, and confirm psql interpolates :'domain' when SQL comes from stdin. If it does not, use psycopg with %s parameters instead, as an optional dependency installed only when this source is enabled. A non-zero exit code or a timeout is an error. The runner must still run this source last.
5. Subfinder source
• Pin one release version. Choose the latest release at implementation time and write it down in one place (the worker README and the install script), not as latest.
• Command, built as an argument list:
args = [settings.subfinder_bin, '-d', domain, '-all', '-silent',
        '-t', '10', '-timeout', '15', '-max-time', '1', '-rl', '8']
proc = subprocess.run(args, capture_output=True, text=True,
                      timeout=settings.subfinder_timeout)  # default 90 s
• Read hosts from stdout. Do not use -o or temp files.
• Validate the domain with the hostname rules in cleaning.py before building the command. A valid hostname never starts with -, so it cannot be read as a flag. Add a test for this.
• On subprocess.TimeoutExpired, make sure the process is dead, then raise a source error. A non-zero exit code is an error that includes the last 200 characters of stderr (no secrets are present).
• If the binary is not found (FileNotFoundError), raise a source error that says subfinder is not installed or not on PATH. Do not crash the runner.
• Do not mount or write a provider config with API keys. Only free sources run; -all is fine.
• -max-time is in minutes. SUBFINDER_TIMEOUT_SECONDS (default 90) is the hard limit and must be larger than the minute it is given.
• Tag everything this source returns as subfinder, not with subfinder’s internal sources.
• Tests use an injected run callable, never a real binary.
Setting
Default
Purpose
SUBFINDER_BIN
subfinder
Name or full path of the binary, for example C:\tools\subfinder\subfinder.exe
SUBFINDER_TIMEOUT_SECONDS
90
Hard subprocess limit
5.1 Installing subfinder on the PC
1.  Download the pinned release archive for Windows amd64 from the project’s GitHub releases page. Check the exact asset name on the release page when implementing.
2.  Verify its checksum against the checksums file from the same release.
3.  Extract subfinder.exe to a fixed folder, for example C:\tools\subfinder, and either add that folder to PATH or set SUBFINDER_BIN in worker/.env.
4.  Run subfinder -version once and write the version into the worker README.
5.  Do not run subfinder with a provider config containing API keys.
Subfinder is only needed when subfinder appears in ENABLED_SOURCES. The worker must not require it otherwise.
6. Politeness profile (replaces the stealth profile)
The aim is to be a good citizen of free services so they keep working, not to avoid detection. Because the worker now runs from the owner’s own connection, every request comes from one home or office IP address, so staying polite also protects that address from being rate limited.
Setting
Value
Where
Delay between sources
SOURCE_DELAY_SECONDS=2, optionally with random jitter of up to 30 percent, injected so tests stay deterministic
runner
HTTP timeout
min(SOURCE_TIMEOUT_SECONDS, 15); wayback up to 30
each source
Retries
1, only on timeout, 429, 5xx
sources/http.py
Subfinder
-t 10 -rl 8 -timeout 15 -max-time 1
subfinder source
Rescans of the same domain
at most one or two per hour
enforced by the API (duplicate-job 409, optional cooldown), not by the worker
Order
light first, heavy last
ENABLED_SOURCES
Do not add behaviour meant to look like a browser or a person. Do not run several workers at once from the same PC.
7. Timing: stuck-job timeout
The worst case for a job is the sum over enabled sources of timeout times attempts, plus the delays. Example for the full list in section 2:
Source group
Worst case
4 HTTP sources at 15 s, 2 attempts each
120 s
wayback at 30 s, 2 attempts
60 s
subfinder hard limit
90 s
crtsh at 60 s, 2 attempts
120 s
6 delays of 2 s
12 s
Total
about 400 s
Set STUCK_JOB_TIMEOUT_SECONDS (in the API environment) to at least 900 for that setup, and recompute whenever sources or timeouts change. Document the formula next to the setting in .env.example.
If the PC sleeps or shuts down mid-job, the job stays running until stuck-job recovery requeues it. That is expected and needs no special handling in the worker.
8. Cleaning (aligned with WORKER.md)
Nothing new is added to cleaning.py beyond the spec: lowercase, strip whitespace, strip *. and trailing dots, validate hostnames, dedupe, merge source tags, sort. Source-specific extras live in the source: URL parsing in wayback, dns_names flattening in certspotter, the IP column in hackertarget.
9. Docker (optional, not needed on the PC)
The PC runs the worker directly from a virtual environment, so no image is required. Use one only if the worker later moves to a VPS or a container host:
FROM golang:1.23-alpine AS builder
ARG SUBFINDER_VERSION
RUN go install github.com/projectdiscovery/subfinder/v2/cmd/subfinder@${SUBFINDER_VERSION}

FROM python:3.14-slim
COPY --from=builder /go/bin/subfinder /usr/local/bin/subfinder
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
CMD ["python", "main.py"]
Pass SUBFINDER_VERSION as a build argument with the pinned tag, and match the Python version to the worker’s. The image must not contain .env, API keys, or the reference/ folder (add a .dockerignore).
10. Tests (no network, no real binary)
• Per source: saved fixture, parse function, suffix filtering, duplicates, wildcard entries, malformed payload.
• sources/http.py: retry on 5xx and timeout, no retry on 404, byte cap, User-Agent header.
• hackertarget over-quota text raises. Wayback lines with ports and user@ produce clean hostnames.
• Subfinder: argument list is exact, a domain starting with - is rejected, timeout, non-zero exit, and a missing binary become source errors.
• crtsh_pg: no domain text inside the SQL string; psql is called with an argument list; a missing psql is a clear error.
• Runner: one failing source does not stop the others, even with the new sources registered.
11. Build order
1.  feat(worker): add shared HTTP helper for sources
2.  feat(worker): add subdomaincenter, anubis, hackertarget sources
3.  feat(worker): add certspotter and wayback sources
4.  feat(worker): add subfinder source
5.  feat(worker): add optional crt.sh Postgres source
6.  docs(worker): document sources, timing, subfinder install on Windows, and settings
Keep each commit green. Do not enable a new source by default until its tests pass.
12. Acceptance checklist
[ ] Each source is one file plus one registry line.
[ ] No shell strings anywhere; every subprocess call uses an argument list.
[ ] No domain text inside SQL.
[ ] Every source reports ok or an error per source in raw; none fails silently.
[ ] Byte caps and timeouts are enforced and tested.
[ ] Subfinder is pinned, has a hard timeout, never receives an option-like domain, and a missing binary is a clean source error.
[ ] STUCK_JOB_TIMEOUT_SECONDS exceeds the computed worst case.
[ ] Tests pass with no network and no installed binaries.
[ ] No API keys or reference files in the repo; worker/.env is gitignored.