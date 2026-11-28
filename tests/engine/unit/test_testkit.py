import dataclasses

import pytest

from harness_core.engine import models
from harness_core.engine.models import Run
from harness_core.engine.testkit import (
    CrashInjector,
    FakeApprovals,
    FakeAudit,
    FakeClock,
    InMemoryStore,
    SimulatedCrash,
)


def test_clock_moves_only_when_advanced():
    clock = FakeClock(10.0)
    assert clock.now() == 10.0
    clock.advance(5)
    assert clock.now() == 15.0
    with pytest.raises(ValueError):
        clock.advance(-1)


def test_crash_fires_once_at_named_point():
    crash = CrashInjector().arm("p")
    crash.at("other")
    with pytest.raises(SimulatedCrash):
        crash.at("p")
    crash.at("p")  # disarmed after firing


def test_crash_after_n_passes():
    crash = CrashInjector().arm("p", after=2)
    crash.at("p")
    crash.at("p")
    with pytest.raises(SimulatedCrash):
        crash.at("p")


def test_fake_approvals_records_and_scripts():
    approvals = FakeApprovals(script=[("approved", "alice")])
    first = approvals.ask("r1", "agent", "deploy")
    second = approvals.ask("r2", "agent", "deploy")
    assert approvals.status(first).approver == "alice"
    assert approvals.status(second).decision == "pending"
    approvals.resolve(second, "denied", "bob")
    assert approvals.status(second).decision == "denied"
    assert [r["run_id"] for r in approvals.requests] == ["r1", "r2"]


def test_fake_audit_records_and_can_fail():
    audit = FakeAudit()
    audit.emit({"a": 1})
    audit.fail = True
    with pytest.raises(ConnectionError):
        audit.emit({"a": 2})
    assert audit.events == [{"a": 1}]


def test_store_outbox_and_dedupe():
    store = InMemoryStore()
    store.put_run(Run("r1", "o", "a", "h", dedupe_key="k"))
    assert store.find_by_dedupe("o", "k").run_id == "r1"
    assert [e["to"] for e in store.outbox_pending()] == ["queued"]  # written with the run
    oid = store.outbox_add({"to": "queued"})
    assert len(store.outbox_pending()) == 2
    store.outbox_mark_sent(oid)
    assert len(store.outbox_pending()) == 1


def test_models_are_frozen_and_content_free():
    forbidden = {"prompt", "reply", "secret", "password", "api_key", "messages"}
    for cls in (models.Run, models.Step, models.Wait, models.Signal, models.Timer, models.Lease):
        assert not forbidden & {f.name for f in dataclasses.fields(cls)}
    with pytest.raises(dataclasses.FrozenInstanceError):
        Run("r", "o", "a", "h").state = "running"
