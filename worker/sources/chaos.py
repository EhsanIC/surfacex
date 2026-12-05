"""ProjectDiscovery Chaos source. Requires ``CHAOS_API_KEY``."""

import json
from urllib.parse import quote

from cleaning import filter_hosts
from .base import FetchResult, SourceError, SourceNotConfigured
from .http import get_bytes

NAME = "chaos"
URL = "https://dns.projectdiscovery.io/dns/{domain}/subdomains"


def parse(payload: bytes, domain: str) -> list[str]:
    try:
        data = json.loads(payload)
    except ValueError as exc:
        raise SourceError("invalid JSON") from exc
    if not isinstance(data, dict) or not isinstance(
        data.get("subdomains"), list
    ):
        raise SourceError("unexpected response shape")
    labels = data["subdomains"]
    if not all(isinstance(label, str) for label in labels):
        raise SourceError("unexpected response shape")

    hosts: list[str] = []
    for label in labels:
        label = label.strip().lower()
        if not label or label.startswith("*"):
            continue
        hosts.append(label if "." in label else f"{label}.{domain}")
    return hosts


class ChaosSource:
    name = NAME

    def __init__(
        self,
        api_key: str,
        *,
        max_bytes: int = 10 * 1024 * 1024,
        timeout_cap: float = 15.0,
        retry_attempts: int = 1,
        session=None,
    ) -> None:
        if not api_key:
            raise SourceNotConfigured("no api key")
        self.api_key = api_key
        self.max_bytes = max_bytes
        self.timeout_cap = timeout_cap
        self.retry_attempts = retry_attempts
        self._session = session

    def fetch(self, domain: str, *, timeout: float) -> FetchResult:
        body = get_bytes(
            URL.format(domain=quote(domain, safe="")),
            headers={"Authorization": self.api_key},
            timeout=min(timeout, self.timeout_cap),
            max_bytes=self.max_bytes,
            retry_attempts=self.retry_attempts,
            session=self._session,
        )
        kept, dropped = filter_hosts(parse(body, domain), domain)
        return FetchResult(hosts=kept, dropped=dropped)
