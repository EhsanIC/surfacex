"""Tiny in-memory failed-login limiter for the MVP.

One process, reset on restart, not shared across instances. That is enough to
blunt a single client hammering ``/auth/login``; replace it with a shared store
when the API runs more than one instance.
"""

import threading
import time

MAX_FAILURES = 5
WINDOW_SECONDS = 300

# CSV exports are the API's most expensive reads (a count query plus a
# streamed scan), and a human clicks them rarely: ten per hour per client is
# generous headroom that still stops a script hammering the endpoint.
EXPORT_MAX_PER_WINDOW = 10
EXPORT_WINDOW_SECONDS = 3600

_failures: dict[str, list[float]] = {}
_exports: dict[str, list[float]] = {}
_lock = threading.Lock()


def too_many_failures(key: str) -> bool:
    """True when ``key`` has too many failed attempts inside the window."""
    now = time.monotonic()
    with _lock:
        recent = [t for t in _failures.get(key, []) if now - t < WINDOW_SECONDS]
        if recent:
            _failures[key] = recent
        else:
            _failures.pop(key, None)
    return len(recent) >= MAX_FAILURES


def record_failure(key: str) -> None:
    """Count one failed attempt for ``key``."""
    with _lock:
        _failures.setdefault(key, []).append(time.monotonic())


def clear(key: str) -> None:
    """Forget failures for ``key`` (called after a successful login)."""
    with _lock:
        _failures.pop(key, None)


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
        _failures.clear()
        _exports.clear()
