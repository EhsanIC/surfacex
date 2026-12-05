"""VirusTotal v3 source. Requires ``VIRUSTOTAL_API_KEY``. First page only."""

import json
from urllib.parse import quote

from cleaning import filter_hosts
from .base import FetchResult, SourceError, SourceNotConfigured
from .http import get_bytes

NAME = "virustotal"
URL = "https://www.virustotal.com/api/v3/domains/{domain}/subdomains"


def parse(payload: bytes) -> list[str]:
    try:
        data = json.loads(payload)
    except ValueError as exc:
        raise SourceError("invalid JSON") from exc
    if not isinstance(data, dict) or not isinstance(data.get("data"), list):
        raise SourceError("unexpected response shape")

    hosts: list[str] = []
    for item in data["data"]:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str):
            raise SourceError("unexpected response shape")
        hosts.append(item["id"])
    return hosts


class VirusTotalSource:
    name = NAME

    def __init__(
        self,
        api_key: str,
        *,
        limit: int = 40,
        max_bytes: int = 10 * 1024 * 1024,
        timeout_cap: float = 15.0,
        retry_attempts: int = 1,
        session=None,
    ) -> None:
        if not api_key:
            raise SourceNotConfigured("no api key")
        self.api_key = api_key
        self.limit = max(1, int(limit))
        self.max_bytes = max_bytes
        self.timeout_cap = timeout_cap
        self.retry_attempts = retry_attempts
        self._session = session

    def fetch(self, domain: str, *, timeout: float) -> FetchResult:
        body = get_bytes(
            URL.format(domain=quote(domain, safe="")),
            params={"limit": self.limit},
            headers={"x-apikey": self.api_key},
            timeout=min(timeout, self.timeout_cap),
            max_bytes=self.max_bytes,
            retry_attempts=self.retry_attempts,
            session=self._session,
        )
        kept, dropped = filter_hosts(parse(body), domain)
        return FetchResult(hosts=kept, dropped=dropped)
