-- 0002: count claim attempts so a job that keeps killing its worker cannot
-- be requeued forever.
ALTER TABLE jobs ADD COLUMN IF NOT EXISTS attempts INTEGER NOT NULL DEFAULT 0;
