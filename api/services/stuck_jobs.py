"""Recover jobs whose worker died while they were running.

There is no scheduler: every poll of ``GET /worker/jobs/next`` first requeues (or,
after too many attempts, fails) jobs whose lease has expired. That keeps
recovery working on hosts that sleep when idle.

A claimed job carries a lease (``locked_at`` / ``lease_expires_at`` /
``worker_id``). The worker heartbeats while it runs, so a long stage is never
stuck merely because ``started_at`` is old. Jobs claimed before leases
existed have no ``lease_expires_at`` and fall back to the pre-lease rule:
``started_at`` older than ``STUCK_JOB_TIMEOUT_SECONDS``.
"""

import logging

import psycopg

from db.settings import setting

logger = logging.getLogger(__name__)

STUCK_JOB_TIMEOUT_SECONDS = int(setting("STUCK_JOB_TIMEOUT_SECONDS") or 1800)
MAX_JOB_ATTEMPTS = int(setting("MAX_JOB_ATTEMPTS") or 3)
JOB_LEASE_SECONDS = int(setting("JOB_LEASE_SECONDS") or 120)

# A running job is expired when its lease has run out, or -- for a job claimed
# before leases -- when it has been running past the legacy stuck timeout.
_EXPIRED = """
(
    (lease_expires_at IS NOT NULL AND lease_expires_at < now())
    OR (
        lease_expires_at IS NULL
        AND COALESCE(started_at, created_at) < now() - (%s * interval '1 second')
    )
)
"""

_CLEAR_LEASE = "locked_at = NULL, lease_expires_at = NULL, worker_id = NULL"


def validated_lease_seconds(value: int | None = None) -> int:
    """The configured lease length in seconds, validated."""
    seconds = JOB_LEASE_SECONDS if value is None else value
    if seconds <= 0:
        raise ValueError("JOB_LEASE_SECONDS must be greater than 0")
    return seconds


def heartbeat_interval_seconds(value: int | None = None) -> int:
    """How often a worker should heartbeat for this lease: a third of it.

    Three missed heartbeats (slow API, brief network blip) still leave the
    lease valid, while a dead worker's lease expires within one lease window.
    """
    return max(5, validated_lease_seconds(value) // 3)


def requeue_stuck(
    conn: psycopg.Connection,
    *,
    timeout_seconds: int | None = None,
    max_attempts: int | None = None,
    lease_seconds: int | None = None,
) -> tuple[list[int], list[int]]:
    """Requeue lease-expired running jobs; fail them once attempts are exhausted.

    Returns ``(requeued_ids, failed_ids)``. Uses the database clock, so several
    API instances can run this at once without disagreeing. ``timeout_seconds``
    is the legacy fallback for jobs without a lease; ``lease_seconds`` is
    accepted for symmetry/testing -- expiry itself is read from the stored
    ``lease_expires_at``, which claim/heartbeat already computed from it.
    """
    # Validate the lease setting here too, so a bad env value fails loudly at
    # recovery time instead of silently never expiring leases.
    validated_lease_seconds(lease_seconds)
    timeout = STUCK_JOB_TIMEOUT_SECONDS if timeout_seconds is None else timeout_seconds
    limit = MAX_JOB_ATTEMPTS if max_attempts is None else max_attempts

    requeued = [
        row[0]
        for row in conn.execute(
            f"""
            UPDATE jobs
            SET status = 'pending', started_at = NULL, {_CLEAR_LEASE},
                attempts = attempts + 1
            WHERE status = 'running'
              AND {_EXPIRED}
              AND attempts + 1 < %s
            RETURNING id
            """,
            (timeout, limit),
        ).fetchall()
    ]

    failed = [
        row[0]
        for row in conn.execute(
            f"""
            UPDATE jobs
            SET status = 'failed', started_at = NULL, {_CLEAR_LEASE},
                finished_at = now(),
                error = 'timed out after ' || (attempts + 1) || ' attempt(s)'
            WHERE status = 'running'
              AND {_EXPIRED}
              AND attempts + 1 >= %s
            RETURNING id
            """,
            (timeout, limit),
        ).fetchall()
    ]

    if requeued:
        logger.warning("requeued stuck jobs: %s", requeued)
    if failed:
        logger.warning("failed stuck jobs after max attempts: %s", failed)
    return requeued, failed
