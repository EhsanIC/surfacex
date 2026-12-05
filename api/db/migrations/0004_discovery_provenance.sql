-- 0004: make "new since last scan" explicit and stop duplicate active jobs.

-- The job that first found a hostname. NULL for rows created before this
-- migration (they are treated as not-new rather than guessed).
ALTER TABLE subdomains
    ADD COLUMN IF NOT EXISTS first_seen_job_id BIGINT
    REFERENCES jobs(id) ON DELETE SET NULL;

-- One pending/running job per program and domain. Creating another returns 409,
-- and the constraint still holds if two requests race.
CREATE UNIQUE INDEX IF NOT EXISTS uq_jobs_active_program_domain
    ON jobs (program_id, domain) WHERE status IN ('pending', 'running');

-- Latest completed scan per program + domain ("new since last scan").
CREATE INDEX IF NOT EXISTS idx_jobs_program_domain_done_finished
    ON jobs (program_id, domain, finished_at DESC) WHERE status = 'done';

-- Look up the hostnames first found by a given job.
CREATE INDEX IF NOT EXISTS idx_subdomains_program_first_seen_job
    ON subdomains (program_id, first_seen_job_id);
