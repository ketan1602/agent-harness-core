"""Null store contracts — every Null* must satisfy the base interface silently."""

from harness_core.stores.approval import NullApprovalStore
from harness_core.stores.checkpoint import NullCheckpointStore
from harness_core.stores.circuit_breaker import NullCircuitBreaker
from harness_core.stores.episodic import NullEpisodicStore
from harness_core.stores.event_bus import NullAuditEventBus
from harness_core.stores.knowledge_graph import NullKnowledgeGraph


async def test_null_checkpoint_store_is_always_ready():
    store = NullCheckpointStore()
    assert await store.ready() is True


async def test_null_checkpoint_save_and_load_returns_none():
    store = NullCheckpointStore()
    await store.save("run-1", "agent", {"key": "val"})
    result = await store.load("run-1")
    assert result is None


async def test_null_circuit_breaker_never_open():
    cb = NullCircuitBreaker()
    await cb.record_failure("agent")
    await cb.record_failure("agent")
    assert await cb.is_open("agent") is False


async def test_null_circuit_breaker_ready():
    cb = NullCircuitBreaker()
    assert await cb.ready() is True


async def test_null_episodic_search_returns_empty():
    store = NullEpisodicStore()
    await store.upsert("run-1", "some text", {"tag": "test"})
    results = await store.search("some text")
    assert results == []


async def test_null_knowledge_graph_query_returns_empty():
    kg = NullKnowledgeGraph()
    await kg.upsert_node("Agent", {"id": "agent-1", "name": "test"})
    result = await kg.query("MATCH (n) RETURN n")
    assert result == []


async def test_null_approval_store_create_returns_pending():
    store = NullApprovalStore()
    record = await store.create("gate-1", "run-1", "approve this?")
    assert record.status == "pending"
    assert record.gate_id == "gate-1"


async def test_null_approval_store_get_returns_none():
    store = NullApprovalStore()
    result = await store.get("gate-1")
    assert result is None


async def test_null_event_bus_publish_does_not_raise():
    bus = NullAuditEventBus()
    await bus.publish({"event_type": "run_start", "run_id": "run-1"})


async def test_null_event_bus_ready():
    bus = NullAuditEventBus()
    assert await bus.ready() is True
