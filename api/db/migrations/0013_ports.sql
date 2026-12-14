-- 0013: ports stage (Phase 3 of the Technical Roadmap Guide).
--
-- Open ports belong to an IP, not a hostname: many hosts share one IP, so the
-- worker scans each unique IP once and results map back through stored IPs.
-- Closed ports are never stored; a port that stops being seen is only aged
-- out by last_seen. `ip_port_checks` records every completed scan of an IP
-- (even one that found nothing open) so recency eligibility has somewhere to
-- live, and carries the CDN flag and profile used.
--
-- Ports are opt-in twice over: programs.ports_authorized (default false, set
-- only after confirming the program allows port scanning) and the worker's
-- global PORTS_ENABLED env switch. This migration does not add 'ports' to
-- any program's enabled_stages.

ALTER TABLE programs
    ADD COLUMN IF NOT EXISTS ports_authorized BOOLEAN NOT NULL DEFAULT false,
    ADD COLUMN IF NOT EXISTS port_profile TEXT NOT NULL DEFAULT 'top100'
        CHECK (port_profile IN ('top100', 'top1000', 'full'));

CREATE TABLE IF NOT EXISTS open_ports (
    id               BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    program_id       BIGINT NOT NULL REFERENCES programs(id) ON DELETE CASCADE,
    ip               TEXT NOT NULL,
    port             INTEGER NOT NULL CHECK (port BETWEEN 1 AND 65535),
    protocol         TEXT NOT NULL DEFAULT 'tcp' CHECK (protocol IN ('tcp')),
    is_cdn           BOOLEAN NOT NULL DEFAULT false,
    first_seen       TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_seen        TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_checked_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    first_seen_job_id BIGINT REFERENCES jobs(id) ON DELETE SET NULL,
    last_job_id      BIGINT REFERENCES jobs(id) ON DELETE SET NULL,
    UNIQUE (program_id, ip, port, protocol)
);

CREATE INDEX IF NOT EXISTS idx_open_ports_program_ip
    ON open_ports (program_id, ip);
CREATE INDEX IF NOT EXISTS idx_open_ports_program_port
    ON open_ports (program_id, port);

CREATE TABLE IF NOT EXISTS ip_port_checks (
    program_id     BIGINT NOT NULL REFERENCES programs(id) ON DELETE CASCADE,
    ip             TEXT NOT NULL,
    last_checked_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    is_cdn         BOOLEAN NOT NULL DEFAULT false,
    profile        TEXT NOT NULL DEFAULT 'top100',
    PRIMARY KEY (program_id, ip)
);

-- Change events gain a third entity type and kind for ports. Replace the
-- 0012 CHECK constraints (names are Postgres defaults) by pattern, so this
-- stays correct even if a database named them differently.
DO $$
DECLARE
    con record;
BEGIN
    FOR con IN
        SELECT c.conname
        FROM pg_constraint c
        JOIN pg_class t ON t.oid = c.conrelid
        WHERE t.relname = 'changes'
          AND c.contype = 'c'
          AND pg_get_constraintdef(c.oid) LIKE '%entity_type%'
    LOOP
        EXECUTE format('ALTER TABLE changes DROP CONSTRAINT %I', con.conname);
    END LOOP;
END $$;

ALTER TABLE changes
    ADD CONSTRAINT changes_entity_type_check
    CHECK (entity_type IN ('host', 'service', 'port'));

DO $$
DECLARE
    con record;
BEGIN
    FOR con IN
        SELECT c.conname
        FROM pg_constraint c
        JOIN pg_class t ON t.oid = c.conrelid
        WHERE t.relname = 'changes'
          AND c.contype = 'c'
          AND pg_get_constraintdef(c.oid) LIKE '%kind%'
          AND pg_get_constraintdef(c.oid) LIKE '%host_new%'
    LOOP
        EXECUTE format('ALTER TABLE changes DROP CONSTRAINT %I', con.conname);
    END LOOP;
END $$;

ALTER TABLE changes
    ADD CONSTRAINT changes_kind_check
    CHECK (kind IN (
        'host_new',
        'host_became_resolved',
        'host_became_unresolved',
        'ips_changed',
        'cname_changed',
        'service_new',
        'service_status_changed',
        'service_title_changed',
        'service_tech_changed',
        'port_new'));
