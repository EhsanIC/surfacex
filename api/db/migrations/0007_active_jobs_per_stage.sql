-- 0007: allow discovery and DNS to be queued for the same domain.
--
-- The redesigned queue can submit both stages for one domain in a single
-- action. Each job still runs exactly one stage; this index only keeps a
-- duplicate of the *same* stage from being pending or running at once.

DROP INDEX IF EXISTS uq_jobs_active_program_domain;

CREATE UNIQUE INDEX IF NOT EXISTS uq_jobs_active_program_domain_stage
    ON jobs (program_id, domain, stages)
    WHERE status IN ('pending', 'running');
