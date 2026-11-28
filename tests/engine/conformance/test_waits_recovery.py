"""Approval waits, crash recovery around wait writes, and wait validation.
Runs on every store backend."""

import pytest

from harness_core.engine.testkit import SimulatedCrash
from tests.engine.conformance.helpers import LEASE_TTL, do_step, start


def _claimed(engine, **kw):
    run = start(engine, **kw)
    return run, engine.claim("w1")


def test_approval_never_blocks_and_denied_is_recorded(make_engine, env):
    engine = make_engine(**env)
    run, lease = _claimed(engine)
    engine.wait(lease.run_id, lease.epoch, "approval", "deploy:prod", timeout_s=100)
    assert env["approvals"].requests == [
        {
            "request_id": "req-1",
            "run_id": run.run_id,
            "actor": "agent-1",
            "action_ref": "deploy:prod",
        }
    ]
    assert engine.get_wait(run.run_id).request_id == "req-1"
    env["approvals"].resolve("req-1", "denied", "bob")
    engine.tick()
    assert engine.get_run(run.run_id).state == "queued"
    w = engine.get_wait(run.run_id)
    assert (w.state, w.decision, w.approver) == ("rejected", "denied", "bob")


def test_approval_without_approver_fails_closed(make_engine, env):
    engine = make_engine(**env)
    run, lease = _claimed(engine)
    engine.wait(lease.run_id, lease.epoch, "approval", "x")
    env["approvals"].resolve("req-1", "approved", None)
    engine.tick()
    assert engine.get_run(run.run_id).reason == "approver_unknown"


def test_approval_expired_follows_policy(make_engine, env):
    engine = make_engine(**env)
    run, lease = _claimed(engine)
    engine.wait(lease.run_id, lease.epoch, "approval", "x")
    env["approvals"].resolve("req-1", "expired")
    engine.tick()
    assert (engine.get_run(run.run_id).state, engine.get_run(run.run_id).reason) == (
        "failed",
        "needs_human",
    )


@pytest.mark.parametrize("point", ["wait.before_write", "wait.after_write"])
def test_crash_around_wait_write_recovers(make_engine, env, point):
    engine = make_engine(**env)
    run, lease = _claimed(engine)
    do_step(engine, lease, "pre", [])
    env["crash"].arm(point)
    with pytest.raises(SimulatedCrash):
        engine.wait(lease.run_id, lease.epoch, "event", "go", timeout_s=5)
    if point == "wait.before_write":  # nothing written: lease expiry resumes the run
        assert engine.get_run(run.run_id).state == "running"
        env["clock"].advance(LEASE_TTL + 1)
        engine.tick()
        assert engine.get_run(run.run_id).state == "queued"
    else:  # wait is durable: no lease needed, a signal releases it
        assert engine.get_run(run.run_id).state == "waiting"
        engine.signal(run.run_id, "go", "s1")
        assert engine.get_run(run.run_id).state == "queued"
    lease2 = engine.claim("w2")
    assert engine.begin_step(lease2.run_id, lease2.epoch, "pre", "k", True).state == "completed"


def test_crash_during_release_is_retried_by_next_tick(make_engine, env):
    engine = make_engine(**env)
    run, lease = _claimed(engine)
    engine.wait(lease.run_id, lease.epoch, "approval", "x")
    env["approvals"].resolve("req-1", "approved", "alice")
    env["crash"].arm("release.before_write")
    with pytest.raises(SimulatedCrash):
        engine.tick()
    assert engine.get_run(run.run_id).state == "waiting"
    engine.tick()
    assert engine.get_run(run.run_id).state == "queued"


def test_unsupported_and_invalid_waits_rejected(make_engine, env):
    engine = make_engine(**env)
    _, lease = _claimed(engine)
    for kw in (
        {"kind": "child"},
        {"kind": "bogus"},
        {"kind": "timer"},
        {"kind": "event", "policy": "nope"},
    ):
        with pytest.raises(ValueError):
            engine.wait(lease.run_id, lease.epoch, kw.pop("kind"), "t", **kw)
    assert engine.get_run(lease.run_id).state == "running"


def test_waits_hold_no_content(make_engine, env):
    engine = make_engine(**env)
    run, lease = _claimed(engine)
    engine.wait(lease.run_id, lease.epoch, "approval", "deploy:prod")
    engine.signal(run.run_id, "go", "s1", "blob://p")
    keys = {k for rec in env["store"].dump() for k in rec}
    assert not keys & {"prompt", "reply", "secret", "password", "token", "content"}
