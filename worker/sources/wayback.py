"""Wayback Machine CDX source: archived URLs, one per line."""

from urllib.parse import urlsplit

from cleaning import filter_hosts
from .base import FetchResult, SourceError
from .http import get_bytes

NAME = "wayback"
URL = "https://web.archive.org/cdx/search/cdx"


def parse(payload: bytes) -> list[str]:
    text = payload.decode("utf-8", errors="replace").strip()
    if not text:
        return []
    if text.startswith("<"):
        raise SourceError("unexpected HTML response")

    hosts: list[str] = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            host = urlsplit(line).hostname
        except ValueError:
            continue
        if host:
            hosts.append(host)
    return hosts


class WaybackSource:
    name = NAME

    def __init__(
        self,
        *,
        max_bytes: int = 20 * 1024 * 1024,
        timeout_cap: float = 30.0,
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
                "url": f"*.{domain}",
                "fl": "original",
                "collapse": "urlkey",
                "output": "txt",
            },
            timeout=min(timeout, self.timeout_cap),
            max_bytes=self.max_bytes,
            retry_attempts=self.retry_attempts,
            session=self._session,
        )
        kept, dropped = filter_hosts(parse(body), domain)
        return FetchResult(hosts=kept, dropped=dropped)
