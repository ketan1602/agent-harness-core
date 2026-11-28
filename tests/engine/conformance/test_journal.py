"""Conformance 1-4: journal, resume rule, fencing."""

import pytest

from harness_core.engine.errors import StaleEpoch
from tests.engine.conformance.helpers import LEASE_TTL, crash_and_recover, do_step, drive, start

POINTS = ["begin_step.after_journal", "complete_step.before_write", "complete_step.after_write"]


def _runs_per_step(executed, names):
    return {n: sum(1 for e in executed if e[0] == n) for n in names}


@pytest.mark.parametrize("point", POINTS)
def test_01_completed_step_never_runs_twice(make_engine, env, point):
    """Crash at any journal write; steps completed before it are not re-executed."""
    env["crash"].arm(point, after=1 if point.startswith("begin") else 0)
    engine = make_engine(**env)
    run = start(engine)
    executed: list = []
    crash_and_recover(engine, env, "w1", executed)
    done = {s.name for s in env["store"].list_steps(run.run_id) if s.state == "completed"}
    before = _runs_per_step(executed, done)
    drive(engine, "w2", executed)
    assert _runs_per_step(executed, done) == before == dict.fromkeys(done, 1)
    assert engine.get_run(run.run_id).state == "succeeded"


def test_02_interrupted_non_idempotent_step_stops_for_human(make_engine, env):
    """A started non-idempotent step is never retried; run fails needs_human."""
    env["crash"].arm("complete_step.before_write")
    engine = make_engine(**env)
    run = start(engine)
    executed: list = []
    crash_and_recover(engine, env, "w1", executed, idempotent=False)
    assert engine.claim("w2") is None
    after = engine.get_run(run.run_id)
    assert (after.state, after.reason) == ("failed", "needs_human")
    assert len(executed) == 1


def test_03_interrupted_idempotent_step_retried_same_key(make_engine, env):
    """A started idempotent step is retried with the same idempotency key."""
    env["crash"].arm("complete_step.before_write")
    engine = make_engine(**env)
    run = start(engine)
    executed: list = []
    crash_and_recover(engine, env, "w1", executed, idempotent=True)
    drive(engine, "w2", executed)
    s1 = [e for e in executed if e[0] == "s1"]
    assert len(s1) == 2 and s1[0][1] == s1[1][1]
    assert env["store"].list_steps(run.run_id)[0].attempt == 2


def test_04_lost_lease_worker_cannot_write(make_engine, env):
    """A worker with a stale epoch is rejected after another worker took over."""
    engine = make_engine(**env)
    run = start(engine)
    old = engine.claim("w1")
    step = engine.begin_step(old.run_id, old.epoch, "s1", "k1", True)
    env["clock"].advance(LEASE_TTL + 1)
    engine.tick()
    new = engine.claim("w2")
    assert new.run_id == run.run_id and new.epoch > old.epoch
    with pytest.raises(StaleEpoch):
        engine.complete_step(old.run_id, old.epoch, step.seq, "blob://x", "h")
    assert all(s.state != "completed" for s in env["store"].list_steps(run.run_id))
    do_step(engine, new, "s1", [])
