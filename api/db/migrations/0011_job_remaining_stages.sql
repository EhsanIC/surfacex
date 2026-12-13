-- 0011: chained scan flow.
--
-- A chained ("All") run is stored as one job for the first stage plus the
-- stages still to run, in order, in remaining_stages. When a job completes
-- successfully the API creates the next job from this list (same program and
-- domain, first item as its stage, the rest as its remaining_stages). A
-- single-stage job simply has an empty list and chains to nothing. TEXT[]
-- matches every other stage list in this schema.

ALTER TABLE jobs
    ADD COLUMN IF NOT EXISTS remaining_stages TEXT[] NOT NULL DEFAULT '{}';
