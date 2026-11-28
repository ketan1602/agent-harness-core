-- Additive and idempotent. Claim order is fair FIFO (see engine/fairness.py): the claim query
-- takes the first fresh run by created_at and the first resumed run by updated_at, so each
-- bucket gets its own partial index. runs_claim_idx from 001 is no longer used by claim; it is
-- left in place (additive-only) and can be dropped in a later cleanup.
CREATE INDEX IF NOT EXISTS runs_claim_fresh_idx ON runs (created_at, run_id)
  WHERE state = 'queued' AND epoch = 0;
CREATE INDEX IF NOT EXISTS runs_claim_resumed_idx ON runs (updated_at, run_id)
  WHERE state = 'queued' AND epoch > 0;
CREATE INDEX IF NOT EXISTS runs_owner_running_idx ON runs (owner) WHERE state = 'running';
CREATE INDEX IF NOT EXISTS runs_parent_idx ON runs (parent_run_id) WHERE parent_run_id IS NOT NULL;
