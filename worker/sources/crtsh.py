"""crt.sh certificate transparency source.

crt.sh returns one JSON entry per certificate, and ``name_value`` lists every
SAN on that certificate. Certificates routinely include unrelated domains, so
the parser keeps only hosts under the requested domain.
"""

import json

from cleaning import filter_hosts, normalize_hostname
from .base import FetchResult, SourceError
from .http import get_bytes

DEFAULT_BASE_URL = "https://crt.sh"


def _normalize_domain(value: object) -> str:
    domain = normalize_hostname(value)
    if domain is None:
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
        session=None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.max_bytes = max(1, int(max_bytes))
        self.retry_attempts = max(0, int(retry_attempts))
        self._session = session

    def fetch(self, domain: str, *, timeout: float) -> FetchResult:
        domain = _normalize_domain(domain)
        try:
            body = get_bytes(
                self.base_url + "/",
                params={"q": f"%.{domain}", "output": "json"},
                timeout=timeout,
                max_bytes=self.max_bytes,
                retry_attempts=self.retry_attempts,
                session=self._session,
            )
        except SourceError as exc:
            raise SourceError(f"crt.sh: {exc}") from exc

        try:
            data = json.loads(body)
        except ValueError as exc:
            raise SourceError("crt.sh: invalid JSON") from exc
        if not isinstance(data, list):
            raise SourceError("crt.sh: unexpected JSON")

        names: list[str] = []
        for entry in data:
            if not isinstance(entry, dict):
                continue
            value = entry.get("name_value")
            if isinstance(value, str):
                names.extend(value.splitlines())

        kept, dropped = filter_hosts(names, domain)
        return FetchResult(hosts=kept, dropped=dropped)
