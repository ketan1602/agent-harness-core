"""Conformance 5-7: approval, approver check, signal inbox."""

from tests.engine.conformance.helpers import do_step, start


def _wait_for_approval(engine, run_id_hint=None):
    lease = engine.claim("w1")
    do_step(engine, lease, "pre", [])
    engine.wait(lease.run_id, lease.epoch, "approval", "deploy:prod")
    return lease


def test_05_approval_survives_engine_restart(make_engine, env):
    """Pending approval persists across restart; run resumes at the pending step."""
    engine = make_engine(**env)
    run = start(engine)
    _wait_for_approval(engine)
    assert engine.get_run(run.run_id).state == "waiting"
    engine2 = make_engine(**env)  # same store: restart
    env["approvals"].resolve("req-1", "approved", "alice")
    engine2.tick()
    assert engine2.get_run(run.run_id).state == "queued"
    lease = engine2.claim("w2")
    assert engine2.begin_step(lease.run_id, lease.epoch, "pre", "x", True).state == "completed"
    assert engine2.begin_step(lease.run_id, lease.epoch, "post", "y", True).seq == 2


def test_06_approver_recorded_and_never_the_actor(make_engine, env):
    """Approver identity is recorded; approver == run actor is refused."""
    engine = make_engine(**env)
    run = start(engine, actor="agent-1")
    _wait_for_approval(engine)
    env["approvals"].resolve("req-1", "approved", "alice")
    engine.tick()
    assert env["store"].get_wait(run.run_id).approver == "alice"
    run2 = start(engine, actor="agent-2", dedupe_key="two")
    lease = engine.claim("w3")
    engine.wait(lease.run_id, lease.epoch, "approval", "deploy:prod")
    env["approvals"].resolve("req-2", "approved", "agent-2")
    engine.tick()
    refused = engine.get_run(run2.run_id)
    assert (refused.state, refused.reason) == ("failed", "approver_is_actor")


def test_07_signal_before_wait_delivered_once(make_engine, env):
    """A signal sent before the wait is not lost, and is delivered once."""
    engine = make_engine(**env)
    run = start(engine)
    engine.signal(run.run_id, "deploy_done", "sig-1", "blob://p")
    engine.signal(run.run_id, "deploy_done", "sig-1", "blob://p")  # duplicate id
    lease = engine.claim("w1")
    first = engine.wait(lease.run_id, lease.epoch, "event", "deploy_done")
    assert first.state == "released"
    assert engine.get_run(run.run_id).state == "running"
    second = engine.wait(lease.run_id, lease.epoch, "event", "deploy_done")
    assert second.state == "pending"
    assert engine.get_run(run.run_id).state == "waiting"
    signals = env["store"].list_signals(run.run_id)
    assert len(signals) == 1 and signals[0].delivered
