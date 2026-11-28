"""Behaviour beyond conformance 8-10: cancel, children, fair claim, metrics, ask idempotency."""

import pytest

from harness_core.engine.errors import RunCancelled, StaleEpoch
from harness_core.engine.models import Budget
from harness_core.engine.testkit import InMemoryMetrics
from tests.engine.conformance.helpers import do_step, start


def test_cancel_is_cooperative_fenced_and_idempotent(make_engine, env):
    engine = make_engine(**env)
    run = start(engine)
    lease = engine.claim("w1")
    engine.cancel(run.run_id)
    engine.cancel(run.run_id)  # idempotent
    first = engine.get_run(run.run_id).cancel_requested_at
    assert first is not None
    with pytest.raises(RunCancelled):
        engine.begin_step(lease.run_id, lease.epoch, "s1", "k", True)
    engine.finish(lease.run_id, lease.epoch, "cancelled", "cancel_requested")
    assert engine.get_run(run.run_id).state == "cancelled"
    engine.cancel(run.run_id)  # terminal: no-op
    assert engine.get_run(run.run_id).state == "cancelled"


def test_cancel_hard_stop_fences_old_worker(make_engine, env):
    engine = make_engine(**env)
    run = start(engine)
    lease = engine.claim("w1")
    engine.cancel(run.run_id)
    engine.tick()  # inside grace: still running
    assert engine.get_run(run.run_id).state == "running"
    env["clock"].advance(env["cancel_grace_s"] + 1)
    engine.tick()
    assert engine.get_run(run.run_id).state == "cancelled"
    with pytest.raises(StaleEpoch):
        engine.begin_step(lease.run_id, lease.epoch, "s1", "k", True)


def test_cancel_stops_queued_run_on_next_tick(make_engine, env):
    engine = make_engine(**env)
    run = start(engine)
    engine.cancel(run.run_id)
    assert engine.claim("w1") is None  # flagged runs are not claimable
    engine.tick()
    assert engine.get_run(run.run_id).state == "cancelled"


def test_wall_budget_fails_run(make_engine, env):
    engine = make_engine(**env)
    run = start(engine, budget=Budget(max_wall_s=50))
    engine.claim("w1")
    env["clock"].advance(51)
    engine.tick()
    stopped = engine.get_run(run.run_id)
    assert (stopped.state, stopped.reason) == ("failed", "budget:max_wall_s")


def test_parent_waits_on_child_and_resumes(make_engine, env):
    engine = make_engine(**env)
    parent = start(engine)
    lease = engine.claim("w1")
    child = start(engine, parent_run_id=parent.run_id, dedupe_key="c")
    engine.wait(lease.run_id, lease.epoch, "child", child.run_id)
    assert engine.get_run(parent.run_id).state == "waiting"
    engine.tick()
    assert engine.get_run(parent.run_id).state == "waiting"
    cl = engine.claim("w2")
    assert cl.run_id == child.run_id
    engine.finish(cl.run_id, cl.epoch, "succeeded")
    engine.tick()
    assert engine.get_run(parent.run_id).state == "queued"
    wait = engine.get_wait(parent.run_id)
    assert (wait.state, wait.decision) == ("released", "succeeded")


def test_child_wait_rejects_non_child(make_engine, env):
    engine = make_engine(**env)
    start(engine)
    other = start(engine, dedupe_key="o")
    lease = engine.claim("w1")
    target = other.run_id if lease.run_id != other.run_id else start(engine, dedupe_key="z").run_id
    with pytest.raises(ValueError):
        engine.wait(lease.run_id, lease.epoch, "child", target)


def test_child_budget_depth_and_deadline_are_capped(make_engine, env):
    engine = make_engine(**env, max_depth=2)
    parent = start(engine, budget=Budget(max_tokens=100), deadline_s=100)
    lease = engine.claim("w1")
    do_step(engine, lease, "s1", [], tokens=70)
    child = start(
        engine,
        parent_run_id=parent.run_id,
        dedupe_key="c",
        budget=Budget(max_tokens=500),
        deadline_s=900,
    )
    assert child.budget.max_tokens == 30 and child.depth == 1
    assert child.deadline_at == engine.get_run(parent.run_id).deadline_at
    grand = start(engine, parent_run_id=child.run_id, dedupe_key="g")
    assert grand.depth == 2
    with pytest.raises(ValueError):
        start(engine, parent_run_id=grand.run_id, dedupe_key="x")


def test_budget_failure_cascades_to_children(make_engine, env):
    engine = make_engine(**env)
    parent = start(engine, budget=Budget(max_steps=1))
    child = start(engine, parent_run_id=parent.run_id, dedupe_key="c")
    lease = engine.claim("w1")
    do_step(engine, lease, "s1", [])
    do_step(engine, lease, "s2", [])
    assert engine.get_run(child.run_id).state == "cancelled"


def test_resumed_run_does_not_starve_and_yields_only_briefly(make_engine, env):
    engine = make_engine(**env, resume_yield_s=5)
    old = start(engine, dedupe_key="old")
    lease = engine.claim("w1")
    engine.wait(lease.run_id, lease.epoch, "timer", "t", timeout_s=1)
    env["clock"].advance(2)
    engine.tick()  # old is queued again (resumed)
    fresh = start(engine, dedupe_key="fresh")
    assert engine.claim("w2").run_id == fresh.run_id  # fresh arrival inside the window goes first
    env["clock"].advance(10)
    newer = start(engine, dedupe_key="newer")
    assert engine.claim("w3").run_id == old.run_id  # aged past the window: FIFO
    assert engine.claim("w4").run_id == newer.run_id


def test_owner_concurrency_limit_leaves_excess_queued(make_engine, env):
    engine = make_engine(**env, owner_limit=1)
    a1 = start(engine, owner="a", dedupe_key="1")
    env["clock"].advance(1)
    a2 = start(engine, owner="a", dedupe_key="2")
    env["clock"].advance(1)
    b1 = start(engine, owner="b", dedupe_key="3")
    assert engine.claim("w1").run_id == a1.run_id
    assert engine.claim("w2").run_id == b1.run_id  # a is at its limit
    assert engine.claim("w3") is None
    assert engine.get_run(a2.run_id).state == "queued"


def test_wait_metrics_counted_without_content(make_engine, env):
    metrics = InMemoryMetrics()
    engine = make_engine(**env, metrics=metrics)
    start(engine)
    lease = engine.claim("w1")
    engine.wait(lease.run_id, lease.epoch, "timer", "t", timeout_s=5)
    env["clock"].advance(6)
    engine.tick()
    assert metrics.count("waits_opened_total", kind="timer") == 1
    assert metrics.count("waits_settled_total", kind="timer", outcome="released") == 1
    assert metrics.observations[0][0] == "wait_duration_s"


def test_approval_ask_is_idempotent_across_crash_and_retry(make_engine, env):
    from harness_core.engine.testkit import SimulatedCrash

    engine = make_engine(**env)
    start(engine)
    lease = engine.claim("w1")
    env["crash"].arm("wait.before_write")
    with pytest.raises(SimulatedCrash):
        engine.wait(lease.run_id, lease.epoch, "approval", "deploy")
    engine.wait(lease.run_id, lease.epoch, "approval", "deploy")
    assert len(env["approvals"].requests) == 1
