"""Beyond conformance 5-7: timers, timeouts and policies, signal fencing, crash and resume.
Runs on every store backend."""

import pytest

from harness_core.engine.errors import StaleEpoch
from tests.engine.conformance.helpers import LEASE_TTL, start


def _claimed(engine, **kw):
    run = start(engine, **kw)
    return run, engine.claim("w1")


def test_timer_wait_releases_when_due_and_not_before(make_engine, env):
    engine = make_engine(**env)
    run, lease = _claimed(engine)
    w = engine.wait(lease.run_id, lease.epoch, "timer", "sleep", timeout_s=60)
    assert w.state == "pending" and engine.get_run(run.run_id).state == "waiting"
    env["clock"].advance(59)
    engine.tick()
    assert engine.get_run(run.run_id).state == "waiting"
    env["clock"].advance(2)
    engine.tick()
    engine.tick()  # idempotent
    assert engine.get_run(run.run_id).state == "queued"
    assert engine.get_wait(run.run_id).state == "released"
    assert engine.claim("w2").epoch == lease.epoch + 1


@pytest.mark.parametrize(
    "policy,state,reason,wait_state",
    [
        ("escalate", "failed", "needs_human", "timed_out"),
        ("fail", "failed", "wait_timeout", "timed_out"),
        ("continue_with_default", "queued", "", "timed_out"),
    ],
)
def test_wait_timeout_policy(make_engine, env, policy, state, reason, wait_state):
    engine = make_engine(**env)
    run, lease = _claimed(engine)
    engine.wait(lease.run_id, lease.epoch, "event", "never", timeout_s=10, policy=policy)
    env["clock"].advance(11)
    engine.tick()
    got = engine.get_run(run.run_id)
    assert (got.state, got.reason) == (state, reason)
    assert engine.get_wait(run.run_id).state == wait_state


def test_timeout_after_release_is_ignored(make_engine, env):
    engine = make_engine(**env)
    run, lease = _claimed(engine)
    engine.wait(lease.run_id, lease.epoch, "event", "go", timeout_s=10)
    engine.signal(run.run_id, "go", "s1")  # releases at once
    assert engine.get_run(run.run_id).state == "queued"
    env["clock"].advance(11)
    engine.tick()
    assert engine.get_run(run.run_id).state == "queued"
    assert engine.get_wait(run.run_id).decision == "s1"


def test_signal_while_waiting_releases_and_is_delivered_once(make_engine, env):
    engine = make_engine(**env)
    run, lease = _claimed(engine)
    engine.wait(lease.run_id, lease.epoch, "event", "go")
    engine.signal(run.run_id, "other", "s0")
    assert engine.get_run(run.run_id).state == "waiting"
    engine.signal(run.run_id, "go", "s1", "blob://p")
    engine.signal(run.run_id, "go", "s1", "blob://other")
    assert engine.get_run(run.run_id).state == "queued"
    sigs = {s.signal_id: s for s in env["store"].list_signals(run.run_id)}
    assert sigs["s1"].delivered and sigs["s1"].payload_ref == "blob://p"
    assert not sigs["s0"].delivered


def test_old_worker_cannot_consume_signal_or_wait(make_engine, env):
    engine = make_engine(**env)
    run, lease = _claimed(engine)
    engine.signal(run.run_id, "go", "s1")
    env["clock"].advance(LEASE_TTL + 1)
    engine.tick()  # reclaim: epoch bumped, run queued
    with pytest.raises(StaleEpoch):
        engine.wait(lease.run_id, lease.epoch, "event", "go")
    assert not env["store"].list_signals(run.run_id)[0].delivered
