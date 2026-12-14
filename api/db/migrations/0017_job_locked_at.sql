-- 0017: repair drift in the deployed database's 0016.
--
-- The live Neon database already has 0016_job_lease.sql recorded as applied,
-- but from a variant that added only lease_expires_at and worker_id -- it has
-- no locked_at column and no running-lease index. Migration tracking keys on
-- filename only, so migrate.py would skip 0016 there and the claim SQL (which
-- stamps locked_at) would fail. This migration is a no-op on a database that
-- applied 0016 as written, and adds exactly the missing pieces where it did
-- not. Both statements are idempotent.

ALTER TABLE jobs ADD COLUMN IF NOT EXISTS locked_at TIMESTAMPTZ;

CREATE INDEX IF NOT EXISTS idx_jobs_running_lease_expires
    ON jobs (lease_expires_at) WHERE status = 'running';

UPDATE jobs
SET locked_at = COALESCE(started_at, created_at)
WHERE status = 'running' AND locked_at IS NULL;
