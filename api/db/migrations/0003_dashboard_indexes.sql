-- 0003: speed up the "new since last scan" lookup (latest done job per program).
CREATE INDEX IF NOT EXISTS idx_jobs_program_done_finished
    ON jobs (program_id, finished_at DESC) WHERE status = 'done';
