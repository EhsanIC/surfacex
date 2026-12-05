"""Subdomain stage: run every source, merge hosts, build the results payload."""

import time

from cleaning import clean_hosts, merge_sources
from sources.base import SourceResult
from sources.runner import run_sources
from . import SUPPORTED_STAGES

STAGE_NAME = "subdomains"


class AllSourcesFailed(Exception):
    """No source produced a usable response."""


def _source_summary(result: SourceResult, hosts: list[str], invalid: int) -> dict:
    return {
        "status": "ok" if result.error is None else "error",
        "count": len(hosts),
        "dropped": result.dropped + invalid,
        "duration_ms": result.duration_ms,
        "error": result.error,
    }


def run(
    domain: str,
    sources,
    *,
    timeout: float,
    delay: float,
    sleep=time.sleep,
    requested_stages: list[str] | None = None,
    skipped_sources: dict[str, str] | None = None,
) -> dict:
    """Run the subdomain stage and return a ready-to-post results body."""
    skipped = dict(skipped_sources or {})
    results = run_sources(
        domain, sources, timeout=timeout, delay=delay, sleep=sleep
    )

    if not results:
        details = "; ".join(
            f"{name}: {reason}" for name, reason in skipped.items()
        ) or "no sources configured"
        raise AllSourcesFailed(
            f"all sources failed or were skipped: {details}"
        )
    if not any(result.error is None for result in results):
        details = [
            f"{result.name}: {result.error}" for result in results
        ] + [
            f"{name}: skipped ({reason})" for name, reason in skipped.items()
        ]
        raise AllSourcesFailed(f"all sources failed: {'; '.join(details)}")

    cleaned: list[SourceResult] = []
    sources_summary: dict[str, dict] = {
        name: {
            "status": "skipped",
            "count": 0,
            "dropped": 0,
            "duration_ms": 0,
            "error": reason,
        }
        for name, reason in skipped.items()
    }
    for result in results:
        hosts, invalid = clean_hosts(result.hosts, result.name)
        cleaned.append(
            SourceResult(
                name=result.name,
                hosts=hosts,
                dropped=result.dropped,
                error=result.error,
                duration_ms=result.duration_ms,
            )
        )
        sources_summary[result.name] = _source_summary(result, hosts, invalid)

    requested = list(requested_stages or [])
    return {
        "stages_ran": [STAGE_NAME],
        "subdomains": merge_sources(cleaned),
        "raw": {
            "domain": domain,
            "requested_stages": requested,
            "unsupported_stages": [
                stage for stage in requested if stage not in SUPPORTED_STAGES
            ],
            "sources": sources_summary,
            "skipped_sources": skipped,
        },
    }


__all__ = ["AllSourcesFailed", "run", "STAGE_NAME"]
