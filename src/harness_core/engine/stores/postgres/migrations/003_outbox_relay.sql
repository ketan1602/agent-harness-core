-- Additive and idempotent. Outbox delivery bookkeeping, and run audit events written by a
-- trigger so every path that changes a run (claim SQL included) commits its event with it.
ALTER TABLE outbox ADD COLUMN IF NOT EXISTS attempts integer NOT NULL DEFAULT 0;
ALTER TABLE outbox ADD COLUMN IF NOT EXISTS next_at double precision NOT NULL DEFAULT 0;
ALTER TABLE outbox ADD COLUMN IF NOT EXISTS claimed_at double precision;
ALTER TABLE outbox ADD COLUMN IF NOT EXISTS dead boolean NOT NULL DEFAULT false;
CREATE INDEX IF NOT EXISTS outbox_due_idx ON outbox (next_at, outbox_id)
  WHERE NOT sent AND NOT dead AND claimed_at IS NULL;

CREATE OR REPLACE FUNCTION runs_audit() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
  v_from text := NULL;
  v_base jsonb := jsonb_build_object('run_id', NEW.run_id, 'trace_id', NEW.run_id,
    'span_id', NEW.run_id, 'owner', NEW.owner, 'actor', NEW.actor);
BEGIN
  IF TG_OP = 'UPDATE' THEN v_from := OLD.state; END IF;
  IF TG_OP = 'INSERT' OR OLD.state <> NEW.state THEN
    INSERT INTO outbox (payload) VALUES (v_base || jsonb_build_object('type', 'run_state',
      'from', v_from, 'to', NEW.state, 'reason', NEW.reason, 'epoch', NEW.epoch,
      'at', NEW.updated_at));
  END IF;
  IF TG_OP = 'UPDATE' AND OLD.cancel_requested_at IS NULL
     AND NEW.cancel_requested_at IS NOT NULL THEN
    INSERT INTO outbox (payload) VALUES (v_base || jsonb_build_object('type',
      'cancel_requested', 'to', 'cancel_requested', 'state', NEW.state,
      'at', NEW.cancel_requested_at));
  END IF;
  RETURN NULL;
END $$;
DROP TRIGGER IF EXISTS runs_audit_trg ON runs;
CREATE TRIGGER runs_audit_trg AFTER INSERT OR UPDATE ON runs
  FOR EACH ROW EXECUTE FUNCTION runs_audit();
