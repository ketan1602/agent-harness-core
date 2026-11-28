import threading

import pytest

from harness_core.engine.worker import ActivityRegistry, ActivityResult, Worker


def _start(engine, wf="act", **kw):
    return engine.start_run("o1", "agent-1", wf, **kw)


def _worker(env, reg, wid="w1", ttl=30):
    return Worker(env["engine"], reg, wid, ttl, metrics=env["metrics"])


def test_success_records_step_and_metrics(env):
    reg = ActivityRegistry()
    seen = []

    @reg.register("act")
    def act(ctx):
        seen.append((ctx.attempt, ctx.idempotency_key))
        return ActivityResult("blob://r", tokens=5)

    run = _start(env["engine"])
    assert _worker(env, reg).run_once() == "succeeded"
    assert env["engine"].get_run(run.run_id).state == "succeeded"
    step = env["engine"].list_steps(run.run_id)[0]
    assert step.state == "completed" and step.result_ref == "blob://r"
    assert seen == [(1, f"{run.run_id}:act")]
    assert env["metrics"].count("worker_steps_completed_total") == 1
    assert _worker(env, reg).run_once() is None


def test_unknown_activity_and_error_fail_the_run(env):
    reg = ActivityRegistry()

    @reg.register("boom")
    def boom(ctx):
        raise KeyError("x")

    a, b = _start(env["engine"], "nope"), _start(env["engine"], "boom")
    w = _worker(env, reg)
    assert {w.run_once(), w.run_once()} == {"unknown_activity", "failed"}
    assert env["engine"].get_run(a.run_id).reason == "unknown_activity"
    assert env["engine"].get_run(b.run_id).reason == "KeyError"
    assert env["engine"].list_steps(b.run_id)[0].state == "failed"
    assert env["metrics"].count("worker_steps_failed_total") == 1


def test_crash_mid_activity_resumes_on_another_worker(env):
    engine, ran = env["engine"], []
    reg = ActivityRegistry()
    reg.register("act")(lambda ctx: ran.append(ctx.attempt) or "blob://ok")
    run = _start(engine)
    lease = engine.claim("dead-worker")  # claims, begins the step, then dies
    engine.begin_step(run.run_id, lease.epoch, "act", f"{run.run_id}:act", True)
    env["clock"].advance(31)
    engine.tick()
    assert _worker(env, reg, "w2").run_once() == "succeeded"
    assert ran == [2]  # same idempotency key, attempt 2
    assert engine.get_run(run.run_id).state == "succeeded"


def test_crash_mid_non_idempotent_activity_needs_human(env):
    engine, ran = env["engine"], []
    reg = ActivityRegistry()
    reg.register("act", idempotent=False)(lambda ctx: ran.append(1))
    run = _start(engine)
    lease = engine.claim("dead-worker")
    engine.begin_step(run.run_id, lease.epoch, "act", f"{run.run_id}:act", False)
    env["clock"].advance(31)
    engine.tick()
    assert _worker(env, reg, "w2").run_once() is None and ran == []
    final = engine.get_run(run.run_id)
    assert (final.state, final.reason) == ("failed", "needs_human")


def test_completed_step_is_not_re_executed_after_resume(env):
    engine, ran = env["engine"], []
    reg = ActivityRegistry()
    reg.register("act")(lambda ctx: ran.append(1) or "blob://x")
    run = _start(engine)
    lease = engine.claim("w-dead")
    step = engine.begin_step(run.run_id, lease.epoch, "act", f"{run.run_id}:act", True)
    engine.complete_step(run.run_id, lease.epoch, step.seq, "blob://x", "h")  # died before finish
    env["clock"].advance(31)
    engine.tick()
    assert _worker(env, reg, "w2").run_once() == "succeeded"
    assert ran == []


def test_stale_epoch_worker_cannot_write(env):
    engine = env["engine"]
    started, release, ran = threading.Event(), threading.Event(), []
    reg = ActivityRegistry()

    @reg.register("act")
    def act(ctx):
        ran.append(ctx.epoch)
        started.set()
        release.wait(10)
        return "blob://late"

    run = _start(engine)
    out = []
    t = threading.Thread(target=lambda: out.append(_worker(env, reg, "slow").run_once()))
    t.start()
    assert started.wait(10)
    env["clock"].advance(31)
    engine.tick()  # lease expired: epoch bumped, run back to queued
    release.set()
    t.join(10)
    assert out == ["lease_lost"]
    assert engine.get_run(run.run_id).state == "queued"
    assert engine.list_steps(run.run_id)[0].state == "started"  # the late write was rejected
    assert env["metrics"].count("worker_lease_lost_total") == 1
    reg2 = ActivityRegistry()
    reg2.register("act")(lambda ctx: "blob://good")
    assert _worker(env, reg2, "w2").run_once() == "succeeded"


def test_cancel_during_activity_finishes_cancelled(env):
    engine, started = env["engine"], threading.Event()
    reg = ActivityRegistry()

    @reg.register("act")
    def act(ctx):
        started.set()
        ctx.cancelled.wait(10)

    run = _start(engine)
    w = Worker(engine, reg, "w1", 0.3, metrics=env["metrics"])  # heartbeat every 0.1s
    out = []
    t = threading.Thread(target=lambda: out.append(w.run_once()))
    t.start()
    assert started.wait(10)
    engine.cancel(run.run_id)
    t.join(10)
    assert out == ["cancelled"]
    assert engine.get_run(run.run_id).state == "cancelled"


def test_graceful_shutdown_finishes_run_in_hand(env):
    engine, started, release = env["engine"], threading.Event(), threading.Event()
    reg = ActivityRegistry()
    reg.register("act")(lambda ctx: (started.set(), release.wait(10), "blob://z")[2])
    first, second = _start(engine), _start(engine)
    w = _worker(env, reg)
    t = threading.Thread(target=w.run_forever)
    t.start()
    assert started.wait(10)
    w.stop()
    release.set()
    t.join(10)
    assert not t.is_alive()
    states = {engine.get_run(r.run_id).state for r in (first, second)}
    assert states == {"succeeded", "queued"}  # the in-flight run finished, no new claim


def test_duplicate_activity_name_rejected():
    reg = ActivityRegistry()
    reg.register("a")(lambda ctx: None)
    with pytest.raises(ValueError):
        reg.register("a")(lambda ctx: None)
