"""Source interface shared by every provider module."""

from dataclasses import dataclass, field
from typing import Protocol


class SourceError(Exception):
    """A source could not produce results (HTTP, timeout, parse, size)."""


class SourceNotConfigured(Exception):
    """An optional source is enabled but a required setting is missing."""


@dataclass
class FetchResult:
    hosts: list[str] = field(default_factory=list)
    dropped: int = 0  # source-level noise removed (e.g. unrelated SANs)


class Source(Protocol):
    name: str

    def fetch(self, domain: str, *, timeout: float) -> FetchResult:
        """Return hostnames plus how many provider results were filtered."""


@dataclass
class SourceResult:
    name: str
    hosts: list[str] = field(default_factory=list)
    dropped: int = 0
    error: str | None = None
    duration_ms: int = 0
