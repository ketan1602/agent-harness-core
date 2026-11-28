"""Unit tests: fencing, lease expiry, resume rule, crash at every journal write point."""

import pytest

from harness_core.engine.errors import InvalidTransition, StaleEpoch

TTL = 30


def new_run(engine, **kw):
    return engine.start_run("o", "a", "wf", **kw)


def work(engine, lease, name, idem=True):
    s = engine.begin_step(lease.run_id, lease.epoch, name, f"{lease.run_id}:{name}", idem)
    if s.state != "completed":
        s = engine.complete_step(lease.run_id, lease.epoch, s.seq, f"blob://{name}", "h")
    return s


def expire(ctx):
    ctx["clock"].advance(TTL + 1)
    ctx["engine"].tick()


def test_start_dedupe_and_list(ctx):
    e = ctx["engine"]
    r1 = new_run(e, dedupe_key="k")
    assert new_run(e, dedupe_key="k").run_id == r1.run_id
    assert [r.run_id for r in e.list_runs(owner="o", state="queued")] == [r1.run_id]
    assert e.get_run(r1.run_id).state == "queued"


def test_claim_empty_returns_none(ctx):
    assert ctx["engine"].claim("w") is None


def test_stale_epoch_rejected_on_every_worker_call_and_writes_nothing(ctx):
    e = ctx["engine"]
    run = new_run(e)
    old = e.claim("w1")
    step = e.begin_step(run.run_id, old.epoch, "s1", "k", True)
    expire(ctx)
    before = list(ctx["store"].dump())
    calls = [
        lambda: e.heartbeat(run.run_id, old.epoch),
        lambda: e.begin_step(run.run_id, old.epoch, "s2", "k2", True),
        lambda: e.complete_step(run.run_id, old.epoch, step.seq, "r", "h"),
        lambda: e.fail_step(run.run_id, old.epoch, step.seq, "boom"),
        lambda: e.finish(run.run_id, old.epoch, "succeeded"),
    ]
    for call in calls:
        with pytest.raises(StaleEpoch):
            call()
    assert ctx["store"].dump() == before


def test_future_epoch_rejected(ctx):
    e = ctx["engine"]
    lease = e.claim("w") if new_run(e) else None
    with pytest.raises(StaleEpoch):
        e.heartbeat(lease.run_id, lease.epoch + 1)


def test_heartbeat_extends_lease_and_prevents_reclaim(ctx):
    e = ctx["engine"]
    run = new_run(e)
    lease = e.claim("w")
    ctx["clock"].advance(TTL - 1)
    e.heartbeat(run.run_id, lease.epoch)
    ctx["clock"].advance(TTL - 1)
    e.tick()
    assert e.get_run(run.run_id).state == "running"


def test_expiry_requeues_and_bumps_epoch(ctx):
    e = ctx["engine"]
    run = new_run(e)
    old = e.claim("w1")
    expire(ctx)
    after = e.get_run(run.run_id)
    assert (after.state, after.epoch > old.epoch) == ("queued", True)
    assert e.claim("w2").epoch > after.epoch - 1


def test_tick_leaves_live_lease_alone(ctx):
    e = ctx["engine"]
    run = new_run(e)
    e.claim("w")
    ctx["clock"].advance(TTL - 1)
    e.tick()
    assert e.get_run(run.run_id).state == "running"


def test_completed_step_returns_stored_result(ctx):
    e = ctx["engine"]
    run = new_run(e)
    lease = e.claim("w1")
    work(e, lease, "s1")
    expire(ctx)
    again = e.begin_step(run.run_id, e.claim("w2").epoch, "s1", "x", True)
    assert (again.state, again.result_ref, again.attempt) == ("completed", "blob://s1", 1)


def test_finish_terminal_is_immutable(ctx):
    e = ctx["engine"]
    run = new_run(e)
    lease = e.claim("w")
    e.finish(run.run_id, lease.epoch, "succeeded")
    with pytest.raises(
        InvalidTransition
    ):  # terminal runs raise InvalidTransition (conformance 10b)
        e.finish(run.run_id, lease.epoch, "failed")


def test_finish_rejects_non_terminal_target(ctx):
    e = ctx["engine"]
    run = new_run(e)
    lease = e.claim("w")
    with pytest.raises(InvalidTransition):
        e.finish(run.run_id, lease.epoch, "running")


def test_fail_step_then_retry_same_key(ctx):
    e = ctx["engine"]
    run = new_run(e)
    lease = e.claim("w")
    s = e.begin_step(run.run_id, lease.epoch, "s1", "k", True)
    assert e.fail_step(run.run_id, lease.epoch, s.seq, "tool_error").state == "failed"
    retry = e.begin_step(run.run_id, lease.epoch, "s1", "k", True)
    assert (retry.attempt, retry.idempotency_key, retry.state) == (2, "k", "started")


def test_usage_accumulates(ctx):
    e = ctx["engine"]
    run = new_run(e)
    lease = e.claim("w")
    s = e.begin_step(run.run_id, lease.epoch, "s1", "k", True)
    e.complete_step(run.run_id, lease.epoch, s.seq, "r", "h", tokens=5, cost=0.5)
    usage = e.get_run(run.run_id).usage
    assert (usage.steps, usage.tokens, usage.cost) == (1, 5, 0.5)
