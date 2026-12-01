-- SurfaceX schema (MVP: subdomain discovery only)
-- Apply with: psql "$DATABASE_URL" -f api/schema.sql

-- Programs define what you are allowed to scan and which stages are on.
CREATE TABLE IF NOT EXISTS programs (
    id             BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name           TEXT NOT NULL,
    scope          TEXT[] NOT NULL DEFAULT '{}',          -- in-scope domains, e.g. '{example.com,*.example.com}'
    enabled_stages TEXT[] NOT NULL DEFAULT '{subdomains}', -- opt-in stages per program
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Scan jobs; Postgres itself is the queue (FOR UPDATE SKIP LOCKED on /jobs/next).
CREATE TABLE IF NOT EXISTS jobs (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    program_id  BIGINT NOT NULL REFERENCES programs(id) ON DELETE CASCADE,
    domain      TEXT NOT NULL,
    stages      TEXT[] NOT NULL DEFAULT '{subdomains}',
    status      TEXT NOT NULL DEFAULT 'pending'
                CHECK (status IN ('pending', 'running', 'done', 'failed')),
    started_at  TIMESTAMPTZ,
    finished_at TIMESTAMPTZ,
    error       TEXT,
    -- summary counts filled in by the API when results are stored
    found       INTEGER,
    new         INTEGER,
    updated     INTEGER,
    dropped     INTEGER,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- One row per hostname per program; worker results are upserted against this.
CREATE TABLE IF NOT EXISTS subdomains (
    id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    program_id BIGINT NOT NULL REFERENCES programs(id) ON DELETE CASCADE,
    hostname   TEXT NOT NULL,
    sources    TEXT[] NOT NULL DEFAULT '{}',   -- e.g. '{subfinder,crtsh}'
    first_seen TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_seen  TIMESTAMPTZ NOT NULL DEFAULT now(),
    raw        JSONB,                          -- untouched tool output
    UNIQUE (program_id, hostname)
);

-- Queue lookup: one pending job at a time.
CREATE INDEX IF NOT EXISTS idx_jobs_status_pending
    ON jobs (status) WHERE status = 'pending';

-- Program pages: subdomain results per program, newest first.
CREATE INDEX IF NOT EXISTS idx_subdomains_program_first_seen
    ON subdomains (program_id, first_seen DESC);
