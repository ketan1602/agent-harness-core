-- Additive and idempotent. Who asked for the run (authenticated subject or trigger) and the caller's correlation id.
ALTER TABLE runs ADD COLUMN IF NOT EXISTS caller text;
ALTER TABLE runs ADD COLUMN IF NOT EXISTS correlation_id text;
