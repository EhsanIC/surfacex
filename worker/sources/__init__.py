"""Source registry.

Adding a source is one new module plus one registry factory. Factories receive
a dict of settings so a source only reads what it needs.
"""

from dataclasses import dataclass, field

from .anubis import AnubisSource
from .base import (
    FetchResult,
    Source,
    SourceError,
    SourceNotConfigured,
    SourceResult,
)
from .certspotter import CertSpotterSource
from .chaos import ChaosSource
from .crtsh import CrtshSource
from .hackertarget import HackerTargetSource
from .subdomaincenter import SubdomainCenterSource
from .subfinder import SubfinderSource
from .virustotal import VirusTotalSource
from .wayback import WaybackSource

DEFAULT_MAX_BYTES = 10 * 1024 * 1024
DEFAULT_WAYBACK_MAX_BYTES = 20 * 1024 * 1024


def _http_options(options: dict) -> dict:
    return {
        "max_bytes": options.get("source_max_bytes", DEFAULT_MAX_BYTES),
        "retry_attempts": options.get("source_retry_attempts", 1),
    }


def _subdomaincenter(options: dict) -> SubdomainCenterSource:
    return SubdomainCenterSource(**_http_options(options))


def _anubis(options: dict) -> AnubisSource:
    return AnubisSource(**_http_options(options))


def _hackertarget(options: dict) -> HackerTargetSource:
    return HackerTargetSource(**_http_options(options))


def _certspotter(options: dict) -> CertSpotterSource:
    return CertSpotterSource(**_http_options(options))


def _wayback(options: dict) -> WaybackSource:
    return WaybackSource(
        max_bytes=options.get(
            "wayback_max_bytes", DEFAULT_WAYBACK_MAX_BYTES
        ),
        retry_attempts=options.get("source_retry_attempts", 1),
    )


def _chaos(options: dict) -> ChaosSource:
    return ChaosSource(
        options.get("chaos_api_key", ""),
        **_http_options(options),
    )


def _virustotal(options: dict) -> VirusTotalSource:
    return VirusTotalSource(
        options.get("virustotal_api_key", ""),
        limit=options.get("virustotal_limit", 40),
        **_http_options(options),
    )


def _subfinder(options: dict) -> SubfinderSource:
    return SubfinderSource(
        options.get("subfinder_bin", "subfinder"),
        timeout_seconds=options.get("subfinder_timeout", 90.0),
    )


def _crtsh(options: dict) -> CrtshSource:
    return CrtshSource(
        base_url=options.get("crtsh_base_url", "https://crt.sh"),
        max_bytes=options.get(
            "crtsh_max_bytes", options.get("source_max_bytes", 20 * 1024 * 1024)
        ),
        retry_attempts=options.get("source_retry_attempts", 1),
    )


SOURCES = {
    "subdomaincenter": _subdomaincenter,
    "anubis": _anubis,
    "hackertarget": _hackertarget,
    "certspotter": _certspotter,
    "wayback": _wayback,
    "chaos": _chaos,
    "virustotal": _virustotal,
    "subfinder": _subfinder,
    "crtsh": _crtsh,
}


@dataclass
class SourceSelection:
    sources: list[Source] = field(default_factory=list)
    skipped: dict[str, str] = field(default_factory=dict)


def build_sources(names: list[str], **options) -> SourceSelection:
    """Build the requested sources in order, recording unavailable ones.

    Unknown names are fatal. Optional sources that are missing a required
    setting are skipped with a reason, so a single missing key never stops the
    worker or the job.
    """
    missing = [name for name in names if name not in SOURCES]
    if missing:
        raise ValueError(f"unknown source(s): {', '.join(missing)}")

    selection = SourceSelection()
    for name in names:
        try:
            selection.sources.append(SOURCES[name](options))
        except SourceNotConfigured as exc:
            selection.skipped[name] = str(exc)
    return selection


def enabled_sources(names: list[str], **options) -> list[Source]:
    """Build the requested sources and return only the usable ones."""
    return build_sources(names, **options).sources


__all__ = [
    "FetchResult",
    "Source",
    "SourceError",
    "SourceNotConfigured",
    "SourceResult",
    "SourceSelection",
    "SOURCES",
    "build_sources",
    "enabled_sources",
]
