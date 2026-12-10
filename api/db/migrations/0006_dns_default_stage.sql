-- 0006: DNS resolution is available as a stage for programs.
--
-- A job still runs exactly one stage. This only makes DNS selectable in the
-- queue for new and existing programs by default.

ALTER TABLE programs
    ALTER COLUMN enabled_stages SET DEFAULT '{subdomains,dns}';

UPDATE programs
SET enabled_stages = array_append(enabled_stages, 'dns')
WHERE NOT ('dns' = ANY(enabled_stages));

UPDATE programs
SET enabled_stages = array_append(enabled_stages, 'subdomains')
WHERE NOT ('subdomains' = ANY(enabled_stages));
