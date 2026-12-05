"""Cert Spotter source: certificate transparency issuances."""

import json

from cleaning import filter_hosts
from .base import FetchResult, SourceError
from .http import get_bytes

NAME = "certspotter"
URL = "https://api.certspotter.com/v1/issuances"


def parse(payload: bytes) -> list[str]:
    try:
        data = json.loads(payload)
    except ValueError as exc:
        raise SourceError("invalid JSON") from exc
    if not isinstance(data, list):
        raise SourceError("unexpected response shape")

    hosts: list[str] = []
    for item in data:
        if not isinstance(item, dict):
            raise SourceError("unexpected response shape")
        names = item.get("dns_names")
        if not isinstance(names, list) or not all(
            isinstance(name, str) for name in names
        ):
            raise SourceError("unexpected response shape")
        hosts.extend(names)
    return hosts


class CertSpotterSource:
    name = NAME

    def __init__(
        self,
        *,
        max_bytes: int = 10 * 1024 * 1024,
        timeout_cap: float = 15.0,
        retry_attempts: int = 1,
        session=None,
    ) -> None:
        self.max_bytes = max_bytes
        self.timeout_cap = timeout_cap
        self.retry_attempts = retry_attempts
        self._session = session

    def fetch(self, domain: str, *, timeout: float) -> FetchResult:
        body = get_bytes(
            URL,
            params={
                "domain": domain,
                "include_subdomains": "true",
                "expand": "dns_names",
            },
            timeout=min(timeout, self.timeout_cap),
            max_bytes=self.max_bytes,
            retry_attempts=self.retry_attempts,
            session=self._session,
        )
        kept, dropped = filter_hosts(parse(body), domain)
        return FetchResult(hosts=kept, dropped=dropped)
