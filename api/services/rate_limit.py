"""Tiny in-memory failed-login limiter for the MVP.

One process, reset on restart, not shared across instances. That is enough to
blunt a single client hammering ``/auth/login``; replace it with a shared store
when the API runs more than one instance.
"""

import threading
import time

MAX_FAILURES = 5
WINDOW_SECONDS = 300

_failures: dict[str, list[float]] = {}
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


def reset() -> None:
    """Clear all counters (used by tests)."""
    with _lock:
        _failures.clear()
