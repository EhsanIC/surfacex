-- 0009: HTTP hardening (scope-safe redirects, real stale evidence, wildcard
-- signatures, job counters).
--
-- checked/responded make "N checked, M responded" visible on the job row
-- instead of only in the worker log.
--
-- content_length and signature feed the wildcard/parked rule: pages that
-- embed nonces or timestamps rarely share an exact body hash, but they do
-- share status + title + size bucket + favicon. redirects_to_sibling marks a
-- port-80 row whose final URL is another port's URL, so the future table can
-- de-emphasise it.
--
-- failed_checks only moves for services whose hostname was actually checked
-- by a completed run. last_failure_reason records why, and first_seen_job_id
-- powers the dashboard's "new in the latest HTTP job" marker.

ALTER TABLE jobs
    ADD COLUMN IF NOT EXISTS checked   INTEGER,
    ADD COLUMN IF NOT EXISTS responded INTEGER;

ALTER TABLE http_services
    ADD COLUMN IF NOT EXISTS content_length      INTEGER,
    ADD COLUMN IF NOT EXISTS signature           TEXT,
    ADD COLUMN IF NOT EXISTS redirects_to_sibling BOOLEAN NOT NULL DEFAULT false,
    ADD COLUMN IF NOT EXISTS last_failure_reason TEXT,
    ADD COLUMN IF NOT EXISTS changed             BOOLEAN NOT NULL DEFAULT false,
    ADD COLUMN IF NOT EXISTS first_seen_job_id   BIGINT
        REFERENCES jobs(id) ON DELETE SET NULL;

CREATE INDEX IF NOT EXISTS idx_http_services_program_signature
    ON http_services (program_id, signature)
    WHERE signature IS NOT NULL;
