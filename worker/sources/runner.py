"""Sequential source runner.

Sources run one at a time with a delay between them, so the worker never hits
several providers at once. ``sleep`` is injected so tests never really wait.
"""

import time

from .base import SourceResult


def run_sources(
    domain: str,
    sources,
    *,
    timeout: float,
    delay: float,
    sleep=time.sleep,
) -> list[SourceResult]:
    results: list[SourceResult] = []
    for index, source in enumerate(sources):
        if index:
            sleep(delay)  # pace the queue; never hit providers together
        started = time.monotonic()
        try:
            fetched = source.fetch(domain, timeout=timeout)
            hosts = list(fetched.hosts)
            dropped = fetched.dropped
            error = None
        except Exception as exc:  # one source must not stop the rest
            hosts = []
            dropped = 0
            error = f"{type(exc).__name__}: {exc}"
        elapsed = int((time.monotonic() - started) * 1000)
        results.append(SourceResult(source.name, hosts, dropped, error, elapsed))
    return results
