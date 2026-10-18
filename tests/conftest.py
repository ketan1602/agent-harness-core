from unittest.mock import AsyncMock

import pytest
from pydantic import BaseModel

from harness_core._store_factory import StoreBundle
from harness_core.schemas import HarnessConfig
from harness_core.stores.approval import NullApprovalStore
from harness_core.stores.checkpoint import NullCheckpointStore
from harness_core.stores.circuit_breaker import NullCircuitBreaker
from harness_core.stores.episodic import NullEpisodicStore
from harness_core.stores.event_bus import NullAuditEventBus
from harness_core.stores.knowledge_graph import NullKnowledgeGraph


class SampleInput(BaseModel):
    query: str


class SampleOutput(BaseModel):
    answer: str


@pytest.fixture
def harness_config():
    return HarnessConfig(
        max_retry_attempts=2,
        retry_base_delay_seconds=0.01,
        retry_max_delay_seconds=0.05,
    )


@pytest.fixture
def sample_input_schema():
    return SampleInput


@pytest.fixture
def sample_output_schema():
    return SampleOutput


@pytest.fixture
def mock_graph():
    graph = AsyncMock()
    graph.ainvoke.return_value = {"answer": "42"}
    return graph


@pytest.fixture
def null_stores() -> StoreBundle:
    return StoreBundle(
        checkpoint=NullCheckpointStore(),
        circuit_breaker=NullCircuitBreaker(),
        episodic=NullEpisodicStore(),
        knowledge_graph=NullKnowledgeGraph(),
        approval=NullApprovalStore(),
        event_bus=NullAuditEventBus(),
    )
