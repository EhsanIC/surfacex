"""Recover jobs whose worker died while they were running.

There is no scheduler: every poll of ``GET /worker/jobs/next`` first requeues (or,
after too many attempts, fails) jobs that have been ``running`` for too long.
That keeps recovery working on hosts that sleep when idle.
"""

import logging

import psycopg

from db.settings import setting

logger = logging.getLogger(__name__)

STUCK_JOB_TIMEOUT_SECONDS = int(setting("STUCK_JOB_TIMEOUT_SECONDS") or 1800)
MAX_JOB_ATTEMPTS = int(setting("MAX_JOB_ATTEMPTS") or 3)


def requeue_stuck(
    conn: psycopg.Connection,
    *,
    timeout_seconds: int | None = None,
    max_attempts: int | None = None,
) -> tuple[list[int], list[int]]:
    """Requeue stale running jobs; fail them once attempts are exhausted.

    Returns ``(requeued_ids, failed_ids)``. Uses the database clock, so several
    API instances can run this at once without disagreeing.
    """
    timeout = STUCK_JOB_TIMEOUT_SECONDS if timeout_seconds is None else timeout_seconds
    limit = MAX_JOB_ATTEMPTS if max_attempts is None else max_attempts

    requeued = [
        row[0]
        for row in conn.execute(
            """
            UPDATE jobs
            SET status = 'pending', started_at = NULL, attempts = attempts + 1
            WHERE status = 'running'
              AND COALESCE(started_at, created_at) < now() - (%s * interval '1 second')
              AND attempts + 1 < %s
            RETURNING id
            """,
            (timeout, limit),
        ).fetchall()
    ]

    failed = [
        row[0]
        for row in conn.execute(
            """
            UPDATE jobs
            SET status = 'failed', started_at = NULL, finished_at = now(),
                error = 'timed out after ' || (attempts + 1) || ' attempt(s)'
            WHERE status = 'running'
              AND COALESCE(started_at, created_at) < now() - (%s * interval '1 second')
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
