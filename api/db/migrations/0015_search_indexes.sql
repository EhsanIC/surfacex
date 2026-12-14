-- 0015: search/filter indexes for Phase 5 (query syntax over all data).
--
-- The dashboard search now matches inside service titles and tech lists, not
-- only hostnames, so both need indexes: trigram GIN for substring title
-- search (same pg_trgm style as 0010), GIN over the tech array for
-- containment lookups, and a program+status btree for status: filters and
-- the program HTTP list. Native Postgres only — no separate search engine.

CREATE EXTENSION IF NOT EXISTS pg_trgm;

CREATE INDEX IF NOT EXISTS idx_http_services_title_trgm
    ON http_services USING gin (title gin_trgm_ops);

CREATE INDEX IF NOT EXISTS idx_http_services_tech_gin
    ON http_services USING gin (tech);

CREATE INDEX IF NOT EXISTS idx_http_services_program_status
    ON http_services (program_id, status_code);
