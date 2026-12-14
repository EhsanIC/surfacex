-- 0012: change tracking (Phase 2 of the Technical Roadmap Guide).
--
-- `changes` is the event log the API writes, in the same transaction as an
-- ingest upsert, when it sees something genuinely new or different. Workers
-- stay dumb: they post what they saw, the API compares and records events.
-- `notified_at` is groundwork for the later Telegram phase and stays NULL here.
--
-- `stage_baselines` marks the first completed run of a stage for one
-- program+domain. That first run stores data but emits no events, so adding a
-- program, a domain, or a new stage never floods the log. The backfill below
-- only marks combinations that already have stored data (owner decision 2C):
-- a stage that has never run for a domain must NOT be marked, or its first
-- real run would skip the quiet baseline and flood later.
--
-- `pending_title` / `pending_tech` hold a candidate new HTTP title/tech for
-- one run. A title/tech change only becomes an event (and only replaces the
-- stored value) when the same new value is seen on two consecutive checks.

CREATE TABLE IF NOT EXISTS changes (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    program_id      BIGINT NOT NULL REFERENCES programs(id) ON DELETE CASCADE,
    domain          TEXT NOT NULL,
    hostname        TEXT NOT NULL,
    entity_type     TEXT NOT NULL CHECK (entity_type IN ('host', 'service')),
    entity_id       BIGINT,
    kind            TEXT NOT NULL CHECK (kind IN (
        'host_new',
        'host_became_resolved',
        'host_became_unresolved',
        'ips_changed',
        'cname_changed',
        'service_new',
        'service_status_changed',
        'service_title_changed',
        'service_tech_changed')),
    old_value       JSONB,
    new_value       JSONB,
    job_id          BIGINT REFERENCES jobs(id) ON DELETE SET NULL,
    detected_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    acknowledged_at TIMESTAMPTZ,
    notified_at     TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_changes_program_detected
    ON changes (program_id, detected_at DESC, id DESC);
CREATE INDEX IF NOT EXISTS idx_changes_program_domain_detected
    ON changes (program_id, domain, detected_at DESC, id DESC);
CREATE INDEX IF NOT EXISTS idx_changes_program_unacknowledged
    ON changes (program_id) WHERE acknowledged_at IS NULL;
CREATE INDEX IF NOT EXISTS idx_changes_program_entity
    ON changes (program_id, entity_type, entity_id);

CREATE TABLE IF NOT EXISTS stage_baselines (
    program_id            BIGINT NOT NULL REFERENCES programs(id) ON DELETE CASCADE,
    domain                TEXT NOT NULL,
    stage                 TEXT NOT NULL,
    baseline_completed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (program_id, domain, stage)
);

ALTER TABLE http_services
    ADD COLUMN IF NOT EXISTS pending_title TEXT,
    ADD COLUMN IF NOT EXISTS pending_tech  TEXT[] NOT NULL DEFAULT '{}';

-- Backfill (2C): mark only program+domain+stage combinations that already
-- have stored data. Scope entries are cleaned the way normalize_scope does
-- (lowercase, strip '*.', strip trailing dots). Hostname/domain matching uses
-- the right() suffix form so '_'/'%' in names can never act as LIKE wildcards.
INSERT INTO stage_baselines (program_id, domain, stage)
SELECT p.id, d.domain, 'subdomains'
FROM programs p
CROSS JOIN LATERAL (
    SELECT DISTINCT lower(regexp_replace(rtrim(entry, '.'), '^\*\.', '')) AS domain
    FROM unnest(p.scope) AS entry
) d
WHERE EXISTS (
    SELECT 1 FROM subdomains s
    WHERE s.program_id = p.id
      AND (s.hostname = d.domain
           OR right(s.hostname, length(d.domain) + 1) = '.' || d.domain)
)
ON CONFLICT (program_id, domain, stage) DO NOTHING;

INSERT INTO stage_baselines (program_id, domain, stage)
SELECT p.id, d.domain, 'dns'
FROM programs p
CROSS JOIN LATERAL (
    SELECT DISTINCT lower(regexp_replace(rtrim(entry, '.'), '^\*\.', '')) AS domain
    FROM unnest(p.scope) AS entry
) d
WHERE EXISTS (
    SELECT 1 FROM subdomains s
    WHERE s.program_id = p.id
      AND s.dns_checked_at IS NOT NULL
      AND (s.hostname = d.domain
           OR right(s.hostname, length(d.domain) + 1) = '.' || d.domain)
)
ON CONFLICT (program_id, domain, stage) DO NOTHING;

INSERT INTO stage_baselines (program_id, domain, stage)
SELECT p.id, d.domain, 'http'
FROM programs p
CROSS JOIN LATERAL (
    SELECT DISTINCT lower(regexp_replace(rtrim(entry, '.'), '^\*\.', '')) AS domain
    FROM unnest(p.scope) AS entry
) d
WHERE EXISTS (
    SELECT 1 FROM http_services h
    WHERE h.program_id = p.id
      AND (h.hostname = d.domain
           OR right(h.hostname, length(d.domain) + 1) = '.' || d.domain)
)
ON CONFLICT (program_id, domain, stage) DO NOTHING;
