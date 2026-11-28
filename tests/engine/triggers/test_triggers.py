import pytest

from harness_core.engine.engine import Engine
from harness_core.engine.errors import ContentRejected
from harness_core.engine.testkit import FakeClock, InMemoryStore
from harness_core.engine.triggers import build_trigger, register_trigger


@pytest.fixture
def engine():
    return Engine(InMemoryStore(), FakeClock(), 30)


def _timer():
    return build_trigger(
        {
            "kind": "timer",
            "name": "nightly",
            "owner": "o",
            "actor": "a",
            "workflow_hash": "wf",
            "interval_s": 60,
        }
    )


def test_timer_same_slot_is_idempotent_next_slot_new(engine):
    t = _timer()
    a = t.fire(engine, now=120.0)[0]
    assert t.fire(engine, now=179.0)[0].run_id == a.run_id
    assert t.fire(engine, now=180.0)[0].run_id != a.run_id
    assert len(engine.list_runs("o")) == 2


def test_two_scheduler_replicas_start_one_run(engine):
    _timer().fire(engine, now=500.0)
    _timer().fire(engine, now=501.0)
    assert len(engine.list_runs("o")) == 1


def test_event_trigger_dedupes_on_event_id(engine):
    t = build_trigger(
        {"kind": "event", "name": "alert", "owner": "o", "actor": "a", "workflow_hash": "wf"}
    )
    first = t.fire(engine, payload={"event_id": "e1"})[0]
    assert t.fire(engine, payload={"event_id": "e1"})[0].run_id == first.run_id
    assert t.fire(engine, payload={"event_id": "e2"})[0].run_id != first.run_id


def test_event_trigger_rejects_content_and_missing_id(engine):
    t = build_trigger(
        {"kind": "event", "name": "alert", "owner": "o", "actor": "a", "workflow_hash": "wf"}
    )
    with pytest.raises(ContentRejected):
        t.fire(engine, payload={"event_id": "e", "prompt": "hi"})
    with pytest.raises(ValueError):
        t.fire(engine, payload={})
    assert engine.list_runs() == []


def test_registry_unknown_and_duplicate_kind():
    with pytest.raises(ValueError):
        build_trigger({"kind": "nope"})
    with pytest.raises(ValueError):
        register_trigger("timer")(object)
