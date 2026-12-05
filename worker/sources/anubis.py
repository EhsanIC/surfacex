"""AnubisDB source: public JSON list of hostnames."""

import json
from urllib.parse import quote

from cleaning import filter_hosts
from .base import FetchResult, SourceError
from .http import get_bytes

NAME = "anubis"
URL = "https://anubisdb.com/anubis/subdomains/"


def parse(payload: bytes) -> list[str]:
    try:
        data = json.loads(payload)
    except ValueError as exc:
        raise SourceError("invalid JSON") from exc
    if not isinstance(data, list) or not all(
        isinstance(item, str) for item in data
    ):
        raise SourceError("unexpected response shape")
    return data


class AnubisSource:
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
            URL + quote(domain, safe=""),
            timeout=min(timeout, self.timeout_cap),
            max_bytes=self.max_bytes,
            retry_attempts=self.retry_attempts,
            session=self._session,
        )
        kept, dropped = filter_hosts(parse(body), domain)
        return FetchResult(hosts=kept, dropped=dropped)
