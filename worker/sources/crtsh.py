"""crt.sh certificate transparency source.

crt.sh returns one JSON entry per certificate, and ``name_value`` lists every
SAN on that certificate. Certificates routinely include unrelated domains, so
the parser keeps only hosts under the requested domain.
"""

import json
import time
from urllib.parse import urlsplit

import requests

from cleaning import in_domain, normalize_hostname
from .base import FetchResult, SourceError

DEFAULT_BASE_URL = "https://crt.sh"
USER_AGENT = "surfacex-worker/0.1"
_CHUNK_SIZE = 64 * 1024


class _Retryable(Exception):
    """A transient crt.sh failure that is worth one more attempt."""


def _normalize_domain(value: object) -> str:
    if not isinstance(value, str):
        raise SourceError("crt.sh: domain is required")
    domain = value.strip().lower().rstrip(".")
    if domain.startswith("*."):
        domain = domain[2:]
    if not domain or "*" in domain or urlsplit("//" + domain).path != "":
        raise SourceError(f"crt.sh: invalid domain {value!r}")
    if normalize_hostname(domain) is None:
        raise SourceError(f"crt.sh: invalid domain {value!r}")
    return domain


class CrtshSource:
    name = "crtsh"

    def __init__(
        self,
        base_url: str = DEFAULT_BASE_URL,
        *,
        max_bytes: int = 20 * 1024 * 1024,
        retry_attempts: int = 1,
        retry_delay: float = 2.0,
        sleep=time.sleep,
        session=None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.max_bytes = max(1, int(max_bytes))
        self.retry_attempts = max(0, int(retry_attempts))
        self.retry_delay = retry_delay
        self._sleep = sleep
        self._session = session or requests.Session()

    def fetch(self, domain: str, *, timeout: float) -> FetchResult:
        domain = _normalize_domain(domain)
        attempts = 1 + self.retry_attempts
        last_error: Exception | None = None

        for attempt in range(attempts):
            try:
                return self._fetch_once(domain, timeout)
            except _Retryable as exc:
                last_error = exc
                if attempt + 1 >= attempts:
                    break
                self._sleep(self.retry_delay)
            except SourceError:
                raise

        raise SourceError(f"crt.sh: {last_error}") from last_error

    def _fetch_once(self, domain: str, timeout: float) -> FetchResult:
        url = self.base_url + "/"
        try:
            response = self._session.get(
                url,
                params={"q": f"%.{domain}", "output": "json"},
                timeout=timeout,
                stream=True,
                headers={"User-Agent": USER_AGENT},
            )
        except requests.RequestException as exc:
            raise _Retryable(f"{type(exc).__name__}: {exc}") from exc

        try:
            status = response.status_code
            if status == 429 or status >= 500:
                raise _Retryable(f"HTTP {status}")
            if status >= 400:
                raise SourceError(f"crt.sh returned HTTP {status}")
            body = self._read_limited(response)
        finally:
            response.close()

        try:
            data = json.loads(body)
        except ValueError as exc:
            raise SourceError("crt.sh returned invalid JSON") from exc
        if not isinstance(data, list):
            raise SourceError("crt.sh returned unexpected JSON")

        kept: set[str] = set()
        dropped: set[str] = set()
        for entry in data:
            if not isinstance(entry, dict):
                continue
            value = entry.get("name_value")
            if not isinstance(value, str):
                continue
            for line in value.splitlines():
                host = normalize_hostname(line)
                if host is None:
                    if line.strip():
                        dropped.add(line.strip().lower())
                    continue
                if in_domain(host, domain):
                    kept.add(host)
                else:
                    dropped.add(host)

        return FetchResult(hosts=sorted(kept), dropped=len(dropped))

    def _read_limited(self, response) -> bytes:
        chunks: list[bytes] = []
        size = 0
        for chunk in response.iter_content(chunk_size=_CHUNK_SIZE):
            if not chunk:
                continue
            size += len(chunk)
            if size > self.max_bytes:
                raise SourceError(
                    f"crt.sh response exceeded {self.max_bytes} bytes"
                )
            chunks.append(chunk)
        return b"".join(chunks)
