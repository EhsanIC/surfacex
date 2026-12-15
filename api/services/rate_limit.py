"""Tiny in-memory export limiter for the MVP.

One process, reset on restart, not shared across instances. CSV exports are
the API's most expensive reads (a count query plus a streamed scan), and a
human clicks them rarely: ten per hour per client is generous headroom that
still stops a script hammering the endpoint.
"""

import threading
import time

EXPORT_MAX_PER_WINDOW = 10
EXPORT_WINDOW_SECONDS = 3600

_exports: dict[str, list[float]] = {}
_lock = threading.Lock()


def _recent(store: dict[str, list[float]], key: str, window: float) -> list[float]:
    now = time.monotonic()
    recent = [t for t in store.get(key, []) if now - t < window]
    if recent:
        store[key] = recent
    else:
        store.pop(key, None)
    return recent


def allow_export(key: str) -> bool:
    """Record one export for ``key``; False when the hourly budget is spent."""
    with _lock:
        recent = _recent(_exports, key, EXPORT_WINDOW_SECONDS)
        if len(recent) >= EXPORT_MAX_PER_WINDOW:
            return False
        recent.append(time.monotonic())
        _exports[key] = recent
        return True


def reset() -> None:
    """Clear all counters (used by tests)."""
    with _lock:
        _exports.clear()
