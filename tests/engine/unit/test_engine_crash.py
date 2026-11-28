"""Unit tests: crash injected at every journal write point, then lease expiry and recovery."""

import pytest

from harness_core.engine.testkit import SimulatedCrash

TTL = 30


def new_run(engine, **kw):
    return engine.start_run("o", "a", "wf", **kw)


def expire(ctx):
    ctx["clock"].advance(TTL + 1)
    ctx["engine"].tick()


def _has_stuck_non_idempotent(store, run):
    return any(s.state == "started" and not s.idempotent for s in store.list_steps(run.run_id))


def _resume_all(e, run, lease, idem, executed):
    for name in ("s1", "s2"):
        s = e.begin_step(run.run_id, lease.epoch, name, f"k-{name}", idem)
        if s.state != "completed":
            executed.append(name)
            e.complete_step(run.run_id, lease.epoch, s.seq, f"blob://{name}", "h")


CRASH_POINTS = [
    "begin_step.before_write",
    "begin_step.after_journal",
    "complete_step.before_write",
    "complete_step.after_write",
]


@pytest.mark.parametrize("idem", [True, False])
@pytest.mark.parametrize("point", CRASH_POINTS)
@pytest.mark.parametrize("nth", [0, 1])
def test_crash_at_every_journal_point(ctx, point, idem, nth):
    """Nth=0 crashes on step 1 (before anything completed), nth=1 on step 2 (after s1 completed)."""
    e, store = ctx["engine"], ctx["store"]
    ctx["crash"].arm(point, after=nth)
    run = new_run(e)
    executed: list[str] = []
    lease = e.claim("w1")
    with pytest.raises(SimulatedCrash):
        for name in ("s1", "s2"):
            s = e.begin_step(run.run_id, lease.epoch, name, f"k-{name}", idem)
            executed.append(name)
            e.complete_step(run.run_id, lease.epoch, s.seq, f"blob://{name}", "h")
    expire(ctx)
    after = e.get_run(run.run_id)
    if _has_stuck_non_idempotent(store, run):
        assert (after.state, after.reason) == ("failed", "needs_human")
        assert e.claim("w2") is None
        return
    lease2 = e.claim("w2")
    _resume_all(e, run, lease2, idem, executed)
    e.finish(run.run_id, lease2.epoch, "succeeded")
    done = [s for s in store.list_steps(run.run_id)]
    assert [s.state for s in done] == ["completed", "completed"]
    for s in done:  # a completed step ran at most once more only if it was not yet completed
        assert executed.count(s.name) <= 2
    keys = {s.name: s.idempotency_key for s in done}
    assert keys == {"s1": "k-s1", "s2": "k-s2"}
