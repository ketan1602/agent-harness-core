"""Harness integration with backing stores — circuit breaker, checkpoint, event bus."""


from harness_core._store_factory import StoreBundle
from harness_core.harness import AgentHarness
from harness_core.stores.approval import NullApprovalStore
from harness_core.stores.checkpoint import NullCheckpointStore
from harness_core.stores.circuit_breaker import NullCircuitBreaker
from harness_core.stores.episodic import NullEpisodicStore
from harness_core.stores.event_bus import NullAuditEventBus
from harness_core.stores.knowledge_graph import NullKnowledgeGraph


class _OpenCircuitBreaker(NullCircuitBreaker):
    async def is_open(self, key: str) -> bool:
        return True


class _TrackingEventBus(NullAuditEventBus):
    def __init__(self):
        self.published: list[dict] = []

    async def publish(self, event: dict) -> None:
        self.published.append(event)


def _make_harness(graph, config, input_schema, output_schema, circuit_breaker=None,
                  event_bus=None):
    stores = StoreBundle(
        checkpoint=NullCheckpointStore(),
        circuit_breaker=circuit_breaker or NullCircuitBreaker(),
        episodic=NullEpisodicStore(),
        knowledge_graph=NullKnowledgeGraph(),
        approval=NullApprovalStore(),
        event_bus=event_bus or NullAuditEventBus(),
    )
    return AgentHarness(
        graph=graph,
        agent_name="test-agent",
        agent_version="1.0.0",
        input_schema=input_schema,
        output_schema=output_schema,
        config=config,
        stores=stores,
    )


async def test_open_circuit_breaker_returns_failed_result(
    harness_config, mock_graph, sample_input_schema, sample_output_schema
):
    harness = _make_harness(
        mock_graph, harness_config, sample_input_schema, sample_output_schema,
        circuit_breaker=_OpenCircuitBreaker(),
    )
    result = await harness.run({"query": "hello"})
    assert result.success is False
    assert "CircuitOpenError" in result.error_type


async def test_harness_exposes_stores_property(
    harness_config, mock_graph, sample_input_schema, sample_output_schema, null_stores
):
    harness = AgentHarness(
        graph=mock_graph,
        agent_name="test-agent",
        agent_version="1.0.0",
        input_schema=sample_input_schema,
        output_schema=sample_output_schema,
        config=harness_config,
        stores=null_stores,
    )
    assert harness.stores is null_stores


async def test_audit_events_published_to_event_bus(
    harness_config, mock_graph, sample_input_schema, sample_output_schema
):
    bus = _TrackingEventBus()
    harness = _make_harness(
        mock_graph, harness_config, sample_input_schema, sample_output_schema,
        event_bus=bus,
    )
    await harness.run({"query": "hello"})
    event_types = [e["event_type"] for e in bus.published]
    assert "run_start" in event_types
    assert "run_complete" in event_types
