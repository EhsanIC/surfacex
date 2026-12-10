-- 0005: per-hostname DNS resolution, queued as a separate "dns" stage.
--
-- last_seen keeps its existing meaning ("discovery still found this hostname").
-- last_resolved_at is the DNS truth: it only moves when dnsx returns an answer.
-- dns_checked_at moves whenever DNS was asked, resolved or not.
-- An unresolved scan never overwrites ips, cname, last_seen, or last_resolved_at.

ALTER TABLE subdomains
    ADD COLUMN IF NOT EXISTS ips              TEXT[] NOT NULL DEFAULT '{}',
    ADD COLUMN IF NOT EXISTS cname            TEXT,
    ADD COLUMN IF NOT EXISTS resolved         BOOLEAN NOT NULL DEFAULT false,
    ADD COLUMN IF NOT EXISTS last_resolved_at TIMESTAMPTZ,
    -- "we asked DNS about this host" even when the answer was NXDOMAIN.
    -- last_resolved_at only moves on a successful answer.
    ADD COLUMN IF NOT EXISTS dns_checked_at   TIMESTAMPTZ;

CREATE INDEX IF NOT EXISTS idx_subdomains_program_resolved
    ON subdomains (program_id, resolved);

-- Per-scan DNS deltas, alongside the existing discovery counts.
ALTER TABLE jobs
    ADD COLUMN IF NOT EXISTS newly_resolved      INTEGER,
    ADD COLUMN IF NOT EXISTS no_longer_resolving INTEGER;
