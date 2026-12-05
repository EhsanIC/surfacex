"""HackerTarget source: free host search, text lines of ``host,ip``."""

from cleaning import filter_hosts
from .base import FetchResult, SourceError
from .http import get_bytes

NAME = "hackertarget"
URL = "https://api.hackertarget.com/hostsearch/"
_QUOTA_MARKERS = ("api count exceeded", "quota")


def parse(payload: bytes) -> list[str]:
    text = payload.decode("utf-8", errors="replace").strip()
    lower = text.lower()
    if not text:
        return []
    if lower.startswith("<"):
        raise SourceError("unexpected HTML response")
    if lower.startswith("error") or any(
        marker in lower for marker in _QUOTA_MARKERS
    ):
        raise SourceError(text[:200])
    if "no records found" in lower:
        return []

    hosts: list[str] = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        host = line.split(",", 1)[0].strip()
        if host:
            hosts.append(host)
    return hosts


class HackerTargetSource:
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
            params={"q": domain},
            timeout=min(timeout, self.timeout_cap),
            max_bytes=self.max_bytes,
            retry_attempts=self.retry_attempts,
            session=self._session,
        )
        kept, dropped = filter_hosts(parse(body), domain)
        return FetchResult(hosts=kept, dropped=dropped)
