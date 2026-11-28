"""Conformance 11-12: audit outbox and content rule."""

import json

from tests.engine.conformance.helpers import do_step, start

LEAKS = ["sk-LEAKYSECRET99", "Bearer abc.def.ghi"]
FORBIDDEN_KEYS = {"prompt", "reply", "secret", "password", "api_key", "token_value", "messages"}


def _tos(events, run_id):
    return {e["to"] for e in events if e["run_id"] == run_id}


def test_11_every_state_change_has_audit_or_pending_outbox(make_engine, env):
    """Each change is audited with the run's trace id, or pending in the outbox."""
    engine = make_engine(**env)
    run = start(engine)
    lease = engine.claim("w1")
    do_step(engine, lease, "s1", [])
    engine.finish(lease.run_id, lease.epoch, "succeeded")
    engine.tick()
    events = env["audit"].events + env["store"].outbox_pending()
    assert _tos(events, run.run_id) >= {"queued", "running", "succeeded"}
    assert all(e["trace_id"] == run.run_id for e in events if e["run_id"] == run.run_id)


def test_11_sink_down_leaves_events_pending_not_lost(make_engine, env):
    """A failing audit sink never loses an event."""
    env["audit"].fail = True
    engine = make_engine(**env)
    run = start(engine)
    engine.tick()
    assert env["audit"].events == []
    assert "queued" in _tos(env["store"].outbox_pending(), run.run_id)
    env["audit"].fail = False
    engine.tick()
    assert "queued" in _tos(env["audit"].events, run.run_id)


def test_12_no_prompt_reply_or_secret_in_any_record(make_engine, env):
    """Free-text inputs are redacted; no forbidden fields exist in any record."""
    engine = make_engine(**env)
    run = start(engine)
    engine.signal(run.run_id, "note", "sig-1", f"{LEAKS[0]} {LEAKS[1]}")
    lease = engine.claim("w1")
    step = engine.begin_step(lease.run_id, lease.epoch, "s1", "k1", True)
    engine.fail_step(lease.run_id, lease.epoch, step.seq, f"error {LEAKS[0]} {LEAKS[1]}")
    engine.tick()
    stored = json.dumps(env["store"].dump())
    assert not any(leak in stored for leak in LEAKS)
    for record in env["store"].dump():
        assert not FORBIDDEN_KEYS & set(record)
