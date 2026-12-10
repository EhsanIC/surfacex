**Updated guide additions for VirusTotal + Chaos** (and response examples for every source).

Both new sources require API keys (unlike the pure free passive sources already in the guide). Follow the same patterns from the existing document: one Python module per source, shared `sources/http.py` helper, suffix filter inside the source, pure `parse()` function, `FetchResult`, raise on bad shape/quota/errors, no silent failures, byte caps, one retry only on timeout/429/5xx, User-Agent `surfacex-worker/0.1`, etc. Keys come from environment / `worker/.env` (never hard-coded, never committed).

### 2. Source catalogue (updated recommended order)

Insert the two new ones among the light HTTP sources (before subfinder / crtsh). Suggested full order once everything exists:

```
ENABLED_SOURCES=subdomaincenter,anubis,hackertarget,certspotter,wayback,chaos,virustotal,subfinder,crtsh
```

| Order | Registry name   | Endpoint / notes                                                                 | Auth                  | Response shape summary                  | Notes |
|-------|-----------------|----------------------------------------------------------------------------------|-----------------------|-----------------------------------------|-------|
| …     | chaos           | `https://dns.projectdiscovery.io/dns/{domain}/subdomains`                        | `Authorization: <key>` | JSON `{"domain": "...", "subdomains": [...], "count": N}` | ProjectDiscovery Chaos. Rate limit ~60 req/min. Subdomains are relative (need to be joined with the root domain). |
| …     | virustotal      | `https://www.virustotal.com/api/v3/domains/{domain}/subdomains` (paginated)     | `x-apikey: <key>`     | JSONAPI-style list of Domain objects (`data[].id`) + `links.next` + `meta` | Free tier has strict daily/minute limits. Only first page (or a small page limit) is realistic for v1; full pagination is heavier. |

Add the corresponding registry lines and settings (`CHAOS_API_KEY`, `VIRUSTOTAL_API_KEY`) in the worker settings / `.env.example`. Document that these sources are optional and skipped cleanly if the key is missing.

### 4. Per-source notes (new)

**chaos**  
- Header: `Authorization: <CHAOS_API_KEY>` (some clients also accept `Bearer`; stick to the documented form).  
- Path: percent-encode the domain.  
- Response: list of relative labels (sometimes includes `*` or `*.something`). Join each non-wildcard label with the root domain (`label + "." + domain` or just the label if it already looks fully qualified). Apply the normal suffix filter afterwards.  
- Raise on missing key, non-200, or unexpected shape.  
- Keep it early in the order (light HTTP).

**virustotal**  
- Header: `x-apikey: <VIRUSTOTAL_API_KEY>`.  
- Endpoint: `GET /api/v3/domains/{domain}/subdomains?limit=40` (or whatever small limit you choose).  
- Extract hostnames from `data[].id` (they are already FQDNs).  
- For v1 of the source: only the first page. Full cursor pagination is possible later but increases quota burn and runtime.  
- Free-tier rate limits are tight; treat 429 as a retryable error (already covered by the shared helper) and surface quota / auth errors clearly.  
- Apply the suffix filter (VirusTotal can return related names).

Both sources should still obey the shared rules: `get_bytes` (or a thin variant that adds the auth header), pure `parse()`, lower-casing, suffix filter, `FetchResult(hosts=..., dropped=...)`.

### Example response shapes (what each source actually returns)

These are the raw payloads you should write fixtures against and that the `parse()` functions must handle.

**1. subdomaincenter**  
```json
[
  "www.example.com",
  "mail.example.com",
  "api.example.com"
]
```

**2. anubis**  
```json
[
  "www.example.com",
  "dev.example.com",
  "staging.example.com"
]
```

**3. hackertarget** (text, one host,ip per line)  
```
www.example.com,93.184.216.34
mail.example.com,93.184.216.34
api.example.com,93.184.216.34
```
(Quota / error bodies look like plain text starting with “error” or “API count exceeded” — raise.)

**4. certspotter**  
```json
[
  {
    "dns_names": ["*.example.com", "www.example.com", "mail.example.com"]
  },
  {
    "dns_names": ["api.example.com"]
  }
]
```
(Strip leading `*.`, then filter.)

**5. wayback** (text, one URL per line)  
```
http://www.example.com/path
https://api.example.com:443/
http://user@mail.example.com/foo
```
(Parse with `urllib.parse.urlsplit(...).hostname`.)

**6. chaos**  
```json
{
  "domain": "example.com",
  "subdomains": ["*", "*.cfe", "www", "mail", "api", "dev"],
  "count": 6
}
```
(Join relative labels; drop pure wildcards.)

**7. virustotal** (first page)  
```json
{
  "data": [
    {
      "id": "www.example.com",
      "type": "domain",
      "attributes": { ... },
      "links": { "self": "https://www.virustotal.com/api/v3/domains/www.example.com" }
    },
    {
      "id": "mail.example.com",
      "type": "domain",
      ...
    }
  ],
  "links": {
    "self": "https://www.virustotal.com/api/v3/domains/example.com/subdomains?limit=40",
    "next": "https://www.virustotal.com/api/v3/domains/example.com/subdomains?cursor=...&limit=40"
  },
  "meta": {
    "count": 99,
    "cursor": "..."
  }
}
```
(Extract `data[].id`.)

**8. subfinder** (stdout, one host per line)  
```
www.example.com
mail.example.com
api.example.com
```

**9. crtsh** (HTTP JSON – as already specified in WORKER.md)  
Typical shape is a list of objects containing `name_value` (or equivalent); keep the existing parser.

**10. crtsh_pg** (text rows from `psql -t -A`)  
```
www.example.com
mail.example.com
*.example.com
```

### Implementation sketch (same style as the existing subdomaincenter example)

```python
# sources/chaos.py
import json
from urllib.parse import quote

from .base import FetchResult
from .http import SourceError, get_bytes  # or a variant that accepts extra headers

def parse(payload: bytes, domain: str) -> list[str]:
    data = json.loads(payload)
    if not isinstance(data, dict) or "subdomains" not in data:
        raise SourceError("unexpected response shape")
    subs = data["subdomains"]
    if not isinstance(subs, list) or not all(isinstance(x, str) for x in subs):
        raise SourceError("unexpected response shape")
    hosts = []
    for label in subs:
        label = label.strip().lower()
        if not label or label == "*" or label.startswith("*."):
            continue
        if "." in label:
            hosts.append(label)
        else:
            hosts.append(f"{label}.{domain}")
    return hosts

class ChaosSource:
    name = "chaos"

    def fetch(self, domain: str, *, timeout: float) -> FetchResult:
        # key = settings.chaos_api_key; raise cleanly if missing
        body = get_bytes(
            f"https://dns.projectdiscovery.io/dns/{quote(domain, safe='')}/subdomains",
            timeout=min(timeout, 15),
            max_bytes=10_000_000,
            # headers={"Authorization": key, "User-Agent": USER_AGENT}
        )
        hosts = [h.lower() for h in parse(body, domain)]
        kept = [h for h in hosts if h == domain or h.endswith("." + domain)]
        return FetchResult(hosts=kept, dropped=len(hosts) - len(kept))
```

VirusTotal follows the same pattern: auth header `x-apikey`, extract from `data[].id`, optional `?limit=40`, ignore or stop at the first page for v1.

### Tests (extend section 10)

- Fixtures for the exact shapes above (including wildcards, relative labels for Chaos, paginated VT, error/quota text).  
- Missing API key → clear source error (source is simply not usable).  
- 401/403/429 behaviour.  
- Suffix filter still applied.  
- No real network / no real keys in the test suite.

### Build-order / checklist updates

Add to the build order:

- `feat(worker): add chaos source (API-key)`  
- `feat(worker): add virustotal source (API-key, first page only)`  

Acceptance checklist additions:

- [ ] Chaos and VirusTotal are optional (skipped cleanly without keys).  
- [ ] Keys live only in environment / gitignored `.env`.  
- [ ] Response fixtures cover the shapes shown above.  
- [ ] Rate-limit / quota errors are surfaced, never turned into empty “ok” results.

### Politeness / timing impact

Both are light HTTP sources, so they fit the existing `SOURCE_DELAY_SECONDS` and the stuck-job calculation. VirusTotal free-tier quotas are the main practical limit; keep the page size small and do not enable aggressive pagination in the first implementation.

This keeps the guide consistent with the original philosophy (Python modules, shared HTTP helper, explicit errors, testable pure parsers) while adding the two sources you requested. If you want the full rewritten markdown file or the concrete source modules next, just say.
