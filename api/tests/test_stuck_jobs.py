"""Tests for re-queueing jobs whose worker died while they were running."""

import psycopg

from services import stuck_jobs


def make_program(db: psycopg.Connection) -> int:
    """Insert a program and return its id."""
    row = db.execute(
        "INSERT INTO programs (name, scope) VALUES (%s, %s) RETURNING id",
        ("Test Program", ["example.com"]),
    ).fetchone()
    return row[0]


def make_job(
    db: psycopg.Connection,
    program_id: int,
    *,
    status: str = "running",
    attempts: int = 0,
    age_seconds: int | None = None,
) -> int:
    """Insert a job; ``age_seconds`` puts ``started_at`` that far in the past."""
    if age_seconds is None:
        row = db.execute(
            "INSERT INTO jobs (program_id, domain, status, attempts) "
            "VALUES (%s, %s, %s, %s) RETURNING id",
            (program_id, "example.com", status, attempts),
        ).fetchone()
    else:
        row = db.execute(
            "INSERT INTO jobs (program_id, domain, status, attempts, started_at) "
            "VALUES (%s, %s, %s, %s, now() - (%s * interval '1 second')) "
            "RETURNING id",
            (program_id, "example.com", status, attempts, age_seconds),
        ).fetchone()
    return row[0]


def test_stale_running_job_is_requeued(db) -> None:
    program_id = make_program(db)
    job_id = make_job(db, program_id, age_seconds=3600)

    requeued, failed = stuck_jobs.requeue_stuck(db, timeout_seconds=60, max_attempts=3)

    assert requeued == [job_id]
    assert failed == []
    status, attempts, started_at = db.execute(
        "SELECT status, attempts, started_at FROM jobs WHERE id = %s", (job_id,)
    ).fetchone()
    assert (status, attempts, started_at) == ("pending", 1, None)


def test_fresh_running_job_is_left_alone(db) -> None:
    program_id = make_program(db)
    job_id = make_job(db, program_id, age_seconds=10)

    requeued, failed = stuck_jobs.requeue_stuck(db, timeout_seconds=60, max_attempts=3)

    assert (requeued, failed) == ([], [])
    status, attempts = db.execute(
        "SELECT status, attempts FROM jobs WHERE id = %s", (job_id,)
    ).fetchone()
    assert (status, attempts) == ("running", 0)


def test_stuck_job_fails_once_attempts_are_exhausted(db) -> None:
    program_id = make_program(db)
    job_id = make_job(db, program_id, attempts=1, age_seconds=3600)

    requeued, failed = stuck_jobs.requeue_stuck(db, timeout_seconds=60, max_attempts=2)

    assert (requeued, failed) == ([], [job_id])
    status, error, finished_at, started_at = db.execute(
        "SELECT status, error, finished_at, started_at FROM jobs WHERE id = %s",
        (job_id,),
    ).fetchone()
    assert status == "failed"
    assert error == "timed out after 2 attempt(s)"
    assert finished_at is not None
    assert started_at is None


def test_next_job_recovers_and_claims_a_stale_job(
    client, auth, db, monkeypatch
) -> None:
    monkeypatch.setattr(stuck_jobs, "STUCK_JOB_TIMEOUT_SECONDS", 60)
    monkeypatch.setattr(stuck_jobs, "MAX_JOB_ATTEMPTS", 3)
    program_id = make_program(db)
    job_id = make_job(db, program_id, age_seconds=3600)

    response = client.get("/worker/jobs/next", headers=auth)

    assert response.status_code == 200
    assert response.json()["id"] == job_id
    status, attempts, fresh = db.execute(
        "SELECT status, attempts, started_at > now() - interval '1 minute' "
        "FROM jobs WHERE id = %s",
        (job_id,),
    ).fetchone()
    # Requeued (attempts 0 -> 1), then claimed again with a fresh started_at.
    assert (status, attempts, fresh) == ("running", 1, True)


def test_next_job_fails_an_exhausted_stale_job(client, auth, db, monkeypatch) -> None:
    monkeypatch.setattr(stuck_jobs, "STUCK_JOB_TIMEOUT_SECONDS", 60)
    monkeypatch.setattr(stuck_jobs, "MAX_JOB_ATTEMPTS", 2)
    program_id = make_program(db)
    job_id = make_job(db, program_id, attempts=1, age_seconds=3600)

    response = client.get("/worker/jobs/next", headers=auth)

    assert response.status_code == 204
    status, error = db.execute(
        "SELECT status, error FROM jobs WHERE id = %s", (job_id,)
    ).fetchone()
    assert status == "failed"
    assert error == "timed out after 2 attempt(s)"
