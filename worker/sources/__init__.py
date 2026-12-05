"""Source registry.

Adding a source is one new module plus one registry line. Factories receive a
dict of options so a source only reads what it needs.
"""

import time

from .base import FetchResult, Source, SourceError, SourceResult
from .crtsh import CrtshSource


def _crtsh(options: dict) -> CrtshSource:
    return CrtshSource(
        base_url=options.get("crtsh_base_url", "https://crt.sh"),
        max_bytes=options.get("crtsh_max_bytes", 20 * 1024 * 1024),
        retry_attempts=options.get("source_retry_attempts", 1),
        sleep=options.get("sleep", time.sleep),
    )


SOURCES = {
    "crtsh": _crtsh,
}


def enabled_sources(names: list[str], **options) -> list[Source]:
    """Build the requested sources, in order. Unknown names are fatal."""
    missing = [name for name in names if name not in SOURCES]
    if missing:
        raise ValueError(f"unknown source(s): {', '.join(missing)}")
    return [SOURCES[name](options) for name in names]


__all__ = [
    "FetchResult",
    "Source",
    "SourceError",
    "SourceResult",
    "SOURCES",
    "enabled_sources",
]
