-- 0008: HTTP enumeration as a stage.
--
-- One row per host + port. The scheme that answered and the final URL are
-- attributes of that service, so a redirect from 80 to 443 never looks like a
-- duplicate. Previous values are kept in place for later change alerts;
-- nothing here needs a history table.
--
-- A service that stops answering is not deleted. failed_checks increments per
-- HTTP run that misses it, and stale flips on at 3 (the worker/API constant).
-- wildcard marks hosts whose body hash matches many others in the program
-- (parking pages and wildcard DNS), so they do not masquerade as services.

CREATE TABLE IF NOT EXISTS http_services (
    id                   BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    program_id           BIGINT NOT NULL REFERENCES programs(id) ON DELETE CASCADE,
    hostname             TEXT NOT NULL,
    port                 INTEGER NOT NULL CHECK (port BETWEEN 1 AND 65535),
    scheme               TEXT NOT NULL CHECK (scheme IN ('http', 'https')),
    url                  TEXT NOT NULL,
    final_url            TEXT,
    status_code          INTEGER,
    title                TEXT,
    tech                 TEXT[] NOT NULL DEFAULT '{}',
    headers              JSONB NOT NULL DEFAULT '{}'::jsonb,
    favicon              TEXT,
    body_hash            TEXT,
    -- last different values, for "what changed since last check"
    previous_title       TEXT,
    previous_status_code INTEGER,
    previous_favicon     TEXT,
    previous_body_hash   TEXT,
    wildcard             BOOLEAN NOT NULL DEFAULT false,
    stale                BOOLEAN NOT NULL DEFAULT false,
    failed_checks        INTEGER NOT NULL DEFAULT 0,
    first_seen           TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_seen            TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_checked_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_job_id          BIGINT REFERENCES jobs(id) ON DELETE SET NULL,
    UNIQUE (program_id, hostname, port)
);

CREATE INDEX IF NOT EXISTS idx_http_services_program
    ON http_services (program_id, last_checked_at DESC);

CREATE INDEX IF NOT EXISTS idx_http_services_program_host
    ON http_services (program_id, hostname);

CREATE INDEX IF NOT EXISTS idx_http_services_program_hash
    ON http_services (program_id, body_hash)
    WHERE body_hash IS NOT NULL;

-- HTTP probing of in-scope, DNS-resolved hosts is default-on, like DNS.
ALTER TABLE programs
    ALTER COLUMN enabled_stages SET DEFAULT '{subdomains,dns,http}';

UPDATE programs
SET enabled_stages = array_append(enabled_stages, 'http')
WHERE NOT ('http' = ANY(enabled_stages));
