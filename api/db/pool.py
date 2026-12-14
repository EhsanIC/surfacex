"""One shared psycopg connection pool for the API process.

Opening a fresh TCP/TLS connection for every request is the slowest part of a
warm API call. The pool is created once in the FastAPI lifespan and every
router borrows a connection from it, then returns it.

Settings (all optional):
    DB_POOL_MIN_SIZE (default 1)
    DB_POOL_MAX_SIZE (default 10)
    DB_POOL_TIMEOUT_SECONDS (default 30)
"""

from __future__ import annotations

import logging
import random
import time
from contextlib import contextmanager
from typing import Iterator

import psycopg
from psycopg_pool import ConnectionPool

from .settings import database_url, setting

logger = logging.getLogger(__name__)

_pool: ConnectionPool | None = None


def _int_setting(name: str, default: int) -> int:
    raw = setting(name)
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        raise SystemExit(f"{name} must be an integer, got {raw!r}") from None


def open_pool() -> ConnectionPool:
    """Create and open the process-wide pool. Safe to call more than once."""
    global _pool
    if _pool is not None:
        return _pool

    min_size = _int_setting("DB_POOL_MIN_SIZE", 1)
    max_size = max(_int_setting("DB_POOL_MAX_SIZE", 10), min_size)
    timeout = _int_setting("DB_POOL_TIMEOUT_SECONDS", 30)

    pool = ConnectionPool(
        conninfo=database_url(),
        min_size=min_size,
        max_size=max_size,
        timeout=timeout,
        open=False,
        name="surfacex-api",
        # Read endpoints are one statement; autocommit avoids the extra
        # BEGIN/COMMIT round trips that dominate latency against a remote
        # database. Multi-statement writers wrap themselves in
        # ``conn.transaction()`` explicitly.
        # prepare_threshold=None disables server-side named prepared
        # statements: behind Neon's transaction-mode pooler a prepared
        # statement is session state and may not exist on the backend a
        # later transaction lands on.
        kwargs={"autocommit": True, "prepare_threshold": None},
    )
    # Wait for the first connection so a bad DATABASE_URL fails at startup
    # instead of on the first request.
    pool.open(wait=True, timeout=timeout)
    _pool = pool
    logger.info("database pool ready (min=%d max=%d)", min_size, max_size)
    return pool


def close_pool() -> None:
    """Close and forget the pool. Called from the lifespan on shutdown."""
    global _pool
    if _pool is None:
        return
    _pool.close()
    _pool = None


def get_pool() -> ConnectionPool:
    """The open pool, creating it on first use (handy for scripts and tests)."""
    return _pool or open_pool()


_TRANSIENT_ERRORS = (psycopg.OperationalError, psycopg.InterfaceError)
_CONNECT_ATTEMPTS = 3


@contextmanager
def connection() -> Iterator[psycopg.Connection]:
    """Borrow a pooled connection, reviving it first if Neon suspended.

    Checkout is validated with ``SELECT 1`` and retried with backoff on
    transient connection errors, so the first request after the compute
    auto-suspends wakes it instead of failing. Once validated, errors from
    the caller's own queries propagate unchanged (never retried here).
    """
    for attempt in range(_CONNECT_ATTEMPTS):
        validated = False
        try:
            with get_pool().connection() as conn:
                if conn.closed:
                    raise psycopg.OperationalError("pooled connection is closed")
                conn.execute("SELECT 1")
                validated = True
                yield conn
                return
        except _TRANSIENT_ERRORS as exc:
            if validated or attempt == _CONNECT_ATTEMPTS - 1:
                raise
            delay = 0.5 * (2**attempt) + random.uniform(0, 0.25)
            logger.warning(
                "database connection check failed (%s); retrying in %.2fs",
                type(exc).__name__,
                delay,
            )
            time.sleep(delay)
