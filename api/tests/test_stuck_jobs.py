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
    lease_expires_in_seconds: int | None = None,
    worker_id: str | None = None,
) -> int:
    """Insert a job; ``age_seconds`` puts ``started_at`` that far in the past.

    ``lease_expires_in_seconds`` puts ``lease_expires_at`` that far in the
    future (negative = already expired) and stamps ``locked_at = now()``;
    passing it is what makes the job lease-bearing rather than legacy.
    """
    columns = ["program_id", "domain", "status", "attempts"]
    values = ["%s", "%s", "%s", "%s"]
    params: list = [program_id, "example.com", status, attempts]
    if age_seconds is not None:
        columns.append("started_at")
        values.append("now() - (%s * interval '1 second')")
        params.append(age_seconds)
    if lease_expires_in_seconds is not None:
        columns.append("locked_at")
        values.append("now()")
        columns.append("lease_expires_at")
        values.append("now() + (%s * interval '1 second')")
        params.append(lease_expires_in_seconds)
        columns.append("worker_id")
        values.append("%s")
        params.append(worker_id or "worker-1")
    row = db.execute(
        f"INSERT INTO jobs ({', '.join(columns)}) "
        f"VALUES ({', '.join(values)}) RETURNING id",
        params,
    ).fetchone()
    return row[0]


def lease_fields(db: psycopg.Connection, job_id: int):
    """(locked_at, lease_expires_at, worker_id) as stored for a job."""
    return db.execute(
        "SELECT locked_at, lease_expires_at, worker_id FROM jobs WHERE id = %s",
        (job_id,),
    ).fetchone()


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


# --- leases ---------------------------------------------------------------


def test_expired_lease_is_requeued_even_when_started_recently(db) -> None:
    program_id = make_program(db)
    job_id = make_job(
        db, program_id, age_seconds=10, lease_expires_in_seconds=-10
    )

    requeued, failed = stuck_jobs.requeue_stuck(db, timeout_seconds=3600, max_attempts=3)

    assert (requeued, failed) == ([job_id], [])
    status, attempts, started_at = db.execute(
        "SELECT status, attempts, started_at FROM jobs WHERE id = %s", (job_id,)
    ).fetchone()
    assert (status, attempts, started_at) == ("pending", 1, None)
    assert lease_fields(db, job_id) == (None, None, None)


def test_live_lease_is_not_requeued_even_when_started_long_ago(db) -> None:
    # The heartbeat case: started_at is ancient but the lease keeps moving.
    program_id = make_program(db)
    job_id = make_job(
        db, program_id, age_seconds=3600, lease_expires_in_seconds=300
    )

    requeued, failed = stuck_jobs.requeue_stuck(db, timeout_seconds=60, max_attempts=3)

    assert (requeued, failed) == ([], [])
    status, attempts = db.execute(
        "SELECT status, attempts FROM jobs WHERE id = %s", (job_id,)
    ).fetchone()
    assert (status, attempts) == ("running", 0)
    assert lease_fields(db, job_id)[2] == "worker-1"


def test_expired_lease_fails_once_attempts_are_exhausted(db) -> None:
    program_id = make_program(db)
    job_id = make_job(
        db,
        program_id,
        attempts=1,
        age_seconds=10,
        lease_expires_in_seconds=-10,
    )

    requeued, failed = stuck_jobs.requeue_stuck(db, timeout_seconds=3600, max_attempts=2)

    assert (requeued, failed) == ([], [job_id])
    status, error, finished_at = db.execute(
        "SELECT status, error, finished_at FROM jobs WHERE id = %s", (job_id,)
    ).fetchone()
    assert status == "failed"
    assert error == "timed out after 2 attempt(s)"
    assert finished_at is not None
    assert lease_fields(db, job_id) == (None, None, None)


def test_claim_stamps_a_lease(client, auth, db, monkeypatch) -> None:
    monkeypatch.setattr(stuck_jobs, "JOB_LEASE_SECONDS", 300)
    program_id = make_program(db)
    job_id = make_job(db, program_id, status="pending")

    response = client.get("/worker/jobs/next", headers=auth)

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == job_id
    assert body["worker_id"]
    assert body["locked_at"] is not None
    assert body["lease_expires_at"] is not None
    assert body["lease_seconds"] == 300
    assert body["heartbeat_interval_seconds"] == 100
    locked_at, lease_expires_at, worker_id = lease_fields(db, job_id)
    assert worker_id == body["worker_id"]
    assert locked_at is not None
    delta = db.execute(
        "SELECT %s::timestamptz - %s::timestamptz",
        (lease_expires_at.isoformat(), locked_at.isoformat()),
    ).fetchone()[0]
    assert delta.total_seconds() == 300


def claim_one(client, auth, db, monkeypatch):
    """Claim a fresh pending job with a short lease; return (job_id, body)."""
    monkeypatch.setattr(stuck_jobs, "JOB_LEASE_SECONDS", 300)
    program_id = make_program(db)
    job_id = make_job(db, program_id, status="pending")
    body = client.get("/worker/jobs/next", headers=auth).json()
    assert body["id"] == job_id
    return job_id, body


def test_heartbeat_extends_the_lease(client, auth, db, monkeypatch) -> None:
    job_id, body = claim_one(client, auth, db, monkeypatch)
    # Simulate time passing: push the stored lease into the past (the job is
    # still 'running' because no poll has reclaimed it yet).
    db.execute(
        "UPDATE jobs SET lease_expires_at = now() - interval '10 seconds' "
        "WHERE id = %s",
        (job_id,),
    )

    response = client.post(
        f"/worker/jobs/{job_id}/heartbeat",
        json={"worker_id": body["worker_id"]},
        headers=auth,
    )

    assert response.status_code == 200
    reply = response.json()
    assert reply["status"] == "ok"
    assert reply["lease_seconds"] == 300
    assert reply["heartbeat_interval_seconds"] == 100
    locked_at, lease_expires_at, worker_id = lease_fields(db, job_id)
    assert worker_id == body["worker_id"]
    fresh = db.execute(
        "SELECT locked_at > now() - interval '1 minute', "
        "lease_expires_at > now() + interval '4 minutes' FROM jobs WHERE id = %s",
        (job_id,),
    ).fetchone()
    assert fresh == (True, True)


def test_heartbeat_from_another_worker_is_conflict(client, auth, db, monkeypatch) -> None:
    job_id, body = claim_one(client, auth, db, monkeypatch)
    before = lease_fields(db, job_id)

    response = client.post(
        f"/worker/jobs/{job_id}/heartbeat",
        json={"worker_id": "someone-else"},
        headers=auth,
    )

    assert response.status_code == 409
    assert lease_fields(db, job_id) == before


def test_heartbeat_unknown_or_finished_job_is_404(client, auth, db, monkeypatch) -> None:
    job_id, body = claim_one(client, auth, db, monkeypatch)

    missing = client.post(
        "/worker/jobs/999999/heartbeat",
        json={"worker_id": body["worker_id"]},
        headers=auth,
    )
    assert missing.status_code == 404

    db.execute("UPDATE jobs SET status = 'done' WHERE id = %s", (job_id,))
    finished = client.post(
        f"/worker/jobs/{job_id}/heartbeat",
        json={"worker_id": body["worker_id"]},
        headers=auth,
    )
    assert finished.status_code == 404


def test_next_job_recovers_expired_lease_and_reclaims_it(
    client, auth, db, monkeypatch
) -> None:
    monkeypatch.setattr(stuck_jobs, "JOB_LEASE_SECONDS", 300)
    program_id = make_program(db)
    job_id = make_job(
        db, program_id, age_seconds=10, lease_expires_in_seconds=-10
    )

    response = client.get("/worker/jobs/next", headers=auth)

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == job_id
    # Reclaimed under a fresh lease owned by a new worker id.
    assert body["worker_id"] not in (None, "worker-1")
    status, attempts = db.execute(
        "SELECT status, attempts FROM jobs WHERE id = %s", (job_id,)
    ).fetchone()
    assert (status, attempts) == ("running", 1)
    assert lease_fields(db, job_id)[2] == body["worker_id"]
