-- Additive and idempotent: safe to run on every start. Structure, hashes and refs only: never prompts, replies or secrets.
-- Database clock in epoch seconds. Production: exactly now(). Tests replace this function
-- with an offset version (tests/engine/postgres/clock_offset.sql); that never ships.
CREATE OR REPLACE FUNCTION engine_now() RETURNS double precision LANGUAGE sql STABLE AS
$$ SELECT extract(epoch FROM now()) $$;

CREATE TABLE IF NOT EXISTS runs (
  run_id text PRIMARY KEY, owner text NOT NULL, actor text NOT NULL, workflow_hash text NOT NULL,
  state text NOT NULL, reason text NOT NULL DEFAULT '',
  parent_run_id text, depth integer NOT NULL DEFAULT 0,
  max_steps integer, max_tokens bigint, max_cost double precision, max_wall_s double precision,
  usage_steps integer NOT NULL DEFAULT 0, usage_tokens bigint NOT NULL DEFAULT 0,
  usage_cost double precision NOT NULL DEFAULT 0,
  deadline_at double precision, cancel_requested_at double precision, dedupe_key text,
  epoch bigint NOT NULL DEFAULT 0,
  created_at double precision NOT NULL, updated_at double precision NOT NULL,
  UNIQUE (owner, dedupe_key));
CREATE INDEX IF NOT EXISTS runs_claim_idx ON runs (state, created_at, run_id);

CREATE TABLE IF NOT EXISTS steps (
  run_id text NOT NULL REFERENCES runs, seq integer NOT NULL, name text NOT NULL,
  idempotency_key text NOT NULL, idempotent boolean NOT NULL, state text NOT NULL,
  result_ref text, result_hash text, attempt integer NOT NULL DEFAULT 1,
  error_code text NOT NULL DEFAULT '', started_at double precision NOT NULL,
  finished_at double precision, PRIMARY KEY (run_id, seq));

CREATE TABLE IF NOT EXISTS waits (
  run_id text PRIMARY KEY REFERENCES runs, wait_id text NOT NULL UNIQUE, kind text NOT NULL,
  target text NOT NULL, request_id text, timeout_at double precision,
  policy text NOT NULL, state text NOT NULL, decision text, approver text,
  created_at double precision NOT NULL);

CREATE TABLE IF NOT EXISTS signals (
  run_id text NOT NULL REFERENCES runs, signal_id text NOT NULL, name text NOT NULL,
  payload_ref text, delivered boolean NOT NULL DEFAULT false,
  received_at double precision NOT NULL, PRIMARY KEY (run_id, signal_id));

CREATE TABLE IF NOT EXISTS timers (
  timer_id text PRIMARY KEY, run_id text NOT NULL REFERENCES runs,
  due_at double precision NOT NULL, purpose text NOT NULL, fired boolean NOT NULL DEFAULT false);

CREATE TABLE IF NOT EXISTS leases (
  run_id text PRIMARY KEY REFERENCES runs, worker_id text NOT NULL,
  epoch bigint NOT NULL, expires_at double precision NOT NULL);

CREATE TABLE IF NOT EXISTS outbox (
  outbox_id bigserial PRIMARY KEY, payload jsonb NOT NULL, sent boolean NOT NULL DEFAULT false);
