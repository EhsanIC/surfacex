-- 0010: trigram indexes for the inventory search.
--
-- GET /data filters with leading-wildcard ILIKE ('%term%') over hostname,
-- CNAME and program name, which a plain btree cannot accelerate. pg_trgm
-- GIN indexes make those substring searches index-backed as data grows.

CREATE EXTENSION IF NOT EXISTS pg_trgm;

CREATE INDEX IF NOT EXISTS idx_subdomains_hostname_trgm
    ON subdomains USING gin (hostname gin_trgm_ops);

CREATE INDEX IF NOT EXISTS idx_subdomains_cname_trgm
    ON subdomains USING gin (cname gin_trgm_ops);

CREATE INDEX IF NOT EXISTS idx_programs_name_trgm
    ON programs USING gin (name gin_trgm_ops);
