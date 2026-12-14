-- 0016: job leases (Phase 0 remainder of the Technical Roadmap Guide).
--
-- Claiming a job stamps locked_at / lease_expires_at / worker_id. The worker
-- heartbeats while it runs, pushing lease_expires_at forward, so only a job
-- whose worker actually died (lease expired, no heartbeat) is requeued --
-- a long stage is never mistaken for a stuck one just because started_at is
-- old. Jobs claimed before this migration keep the legacy behaviour through
-- the backfill below: lease_expires_at = start + the old stuck timeout
-- (1800s), so they expire exactly when the old started_at rule would have
-- requeued them.

ALTER TABLE jobs ADD COLUMN IF NOT EXISTS locked_at TIMESTAMPTZ;
ALTER TABLE jobs ADD COLUMN IF NOT EXISTS lease_expires_at TIMESTAMPTZ;
ALTER TABLE jobs ADD COLUMN IF NOT EXISTS worker_id TEXT;

CREATE INDEX IF NOT EXISTS idx_jobs_running_lease_expires
    ON jobs (lease_expires_at) WHERE status = 'running';

UPDATE jobs
SET locked_at = COALESCE(started_at, created_at),
    lease_expires_at = COALESCE(started_at, created_at) + interval '1800 seconds'
WHERE status = 'running' AND lease_expires_at IS NULL;
