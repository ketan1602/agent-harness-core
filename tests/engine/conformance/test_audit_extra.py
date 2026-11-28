"""Behaviour beyond conformance 11-12: relay retries, dedupe, guard, audit coverage, durability."""

import pytest

from harness_core.engine.errors import ContentRejected, RunCancelled
from harness_core.engine.testkit import FakeAudit, SimulatedCrash
from tests.engine.conformance.helpers import start


class CountingAudit(FakeAudit):
    def __init__(self) -> None:
        super().__init__()
        self.calls = 0

    def emit(self, event: dict) -> None:
        self.calls += 1
        super().emit(event)


def test_backoff_first_retry_immediate_then_exponential(make_engine, env):
    env["audit"] = audit = CountingAudit()
    audit.fail = True
    engine = make_engine(**env)
    start(engine)
    engine.tick()
    assert audit.calls == 1
    engine.tick()  # first retry is immediate
    assert audit.calls == 2
    engine.tick()  # second failure scheduled the next try 1s out
    assert audit.calls == 2
    env["clock"].advance(1.5)
    engine.tick()
    assert audit.calls == 3
    audit.fail = False
    env["clock"].advance(2.5)  # third failure: next try 2s out
    engine.tick()
    assert [e["to"] for e in audit.events] == ["queued"]


def test_events_carry_unique_dedupe_ids_and_redelivery_reuses_them(make_engine, env):
    env["crash"].arm("outbox.after_emit")
    engine = make_engine(**env)
    run = start(engine)
    with pytest.raises(SimulatedCrash):  # sent, but the row was never marked sent
        engine.tick()
    first = env["audit"].events[0]["event_id"]
    engine.tick()  # claimed by the dead relay: invisible until the sweep
    assert len(env["audit"].events) == 1
    env["clock"].advance(61)
    engine.tick()
    ids = [e["event_id"] for e in env["audit"].events if e["run_id"] == run.run_id]
    assert ids == [first, first]  # at-least-once: same id, so consumers can dedupe
    engine.tick()
    assert len(env["audit"].events) == 2
    assert env["store"].outbox_pending() == []


def test_approval_and_cancel_are_audited(make_engine, env):
    engine = make_engine(**env)
    run = start(engine)
    lease = engine.claim("w1")
    engine.wait(lease.run_id, lease.epoch, "approval", "action-1", timeout_s=60)
    env["approvals"].resolve("req-1", "approved", "approver-1")
    engine.tick()
    engine.cancel(run.run_id)
    engine.tick()
    engine.tick()
    events = [e for e in env["audit"].events if e["run_id"] == run.run_id]
    types = [e["type"] for e in events]
    assert "approval_requested" in types and "cancel_requested" in types
    decided = next(e for e in events if e["type"] == "approval_decided")
    assert (decided["decision"], decided["approver"]) == ("approved", "approver-1")
    assert events[-1]["to"] == "cancelled"
    assert all(e["trace_id"] == run.run_id for e in events)


def test_guard_rejects_content_like_events_at_the_store_port(env):
    store = env["store"]
    for bad in ({"prompt": "hi"}, {"nested": {"Reply": "x"}}, {"note": "key sk-ABCDEFGH12345"}):
        with pytest.raises(ContentRejected):
            store.outbox_add(bad)
    assert store.outbox_pending() == []


def test_heartbeat_reports_pending_cancel(make_engine, env):
    engine = make_engine(**env)
    run = start(engine)
    lease = engine.claim("w1")
    engine.heartbeat(lease.run_id, lease.epoch)
    engine.cancel(run.run_id)
    with pytest.raises(RunCancelled):
        engine.heartbeat(lease.run_id, lease.epoch)


def test_deadline_survives_a_crash_after_run_creation(make_engine, env):
    """The deadline lives on the run row, so there is no timer write to lose."""
    engine = make_engine(**env)
    run = start(engine, deadline_s=30)
    restarted = make_engine(**env)  # the creating process died right after start_run
    assert not [r for r in env["store"].dump() if "timer_id" in r]
    env["clock"].advance(31)
    restarted.tick()
    stopped = restarted.get_run(run.run_id)
    assert (stopped.state, stopped.reason) == ("expired", "deadline")
