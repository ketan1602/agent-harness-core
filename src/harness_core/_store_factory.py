from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass

from harness_core.logger import get_logger
from harness_core.stores.approval import NullApprovalStore, PostgresApprovalStore
from harness_core.stores.base import (
    ApprovalStoreBase,
    AuditEventBusBase,
    CheckpointStoreBase,
    CircuitBreakerBase,
    EpisodicStoreBase,
    KnowledgeGraphBase,
)
from harness_core.stores.checkpoint import NullCheckpointStore, PostgresCheckpointStore
from harness_core.stores.circuit_breaker import NullCircuitBreaker, RedisCircuitBreaker
from harness_core.stores.episodic import NullEpisodicStore, QdrantEpisodicStore
from harness_core.stores.event_bus import NullAuditEventBus, RabbitMQAuditEventBus
from harness_core.stores.knowledge_graph import Neo4jKnowledgeGraph, NullKnowledgeGraph

logger = get_logger(__name__)


@dataclass
class StoreBundle:
    checkpoint: CheckpointStoreBase
    circuit_breaker: CircuitBreakerBase
    episodic: EpisodicStoreBase
    knowledge_graph: KnowledgeGraphBase
    approval: ApprovalStoreBase
    event_bus: AuditEventBusBase


def build_stores(
    embed_fn: Callable[[str], list[float]] | None = None,
) -> StoreBundle:
    """Instantiate stores from env vars. Missing var → Null implementation (capability inactive).

    embed_fn — optional embedding function for QdrantEpisodicStore semantic search.
    Accepts sync or async callables: ``Callable[[str], list[float]]``.
    When omitted, Qdrant stores zero-vectors (payload search still works).
    """
    postgres_url = os.environ.get("POSTGRES_URL")
    redis_url = os.environ.get("REDIS_URL")
    qdrant_url = os.environ.get("QDRANT_URL")
    neo4j_url = os.environ.get("NEO4J_URL")
    rabbitmq_url = os.environ.get("RABBITMQ_URL")

    checkpoint: CheckpointStoreBase = (
        PostgresCheckpointStore(postgres_url) if postgres_url else NullCheckpointStore()
    )
    circuit_breaker: CircuitBreakerBase = (
        RedisCircuitBreaker(redis_url) if redis_url else NullCircuitBreaker()
    )
    episodic: EpisodicStoreBase = (
        QdrantEpisodicStore(qdrant_url, embed_fn=embed_fn) if qdrant_url else NullEpisodicStore()
    )
    knowledge_graph: KnowledgeGraphBase = _build_knowledge_graph(neo4j_url)
    approval: ApprovalStoreBase = (
        PostgresApprovalStore(postgres_url) if postgres_url else NullApprovalStore()
    )
    event_bus: AuditEventBusBase = (
        RabbitMQAuditEventBus(rabbitmq_url) if rabbitmq_url else NullAuditEventBus()
    )

    logger.info(
        "harness_stores_activated",
        checkpoint=type(checkpoint).__name__,
        circuit_breaker=type(circuit_breaker).__name__,
        episodic=type(episodic).__name__,
        knowledge_graph=type(knowledge_graph).__name__,
        approval=type(approval).__name__,
        event_bus=type(event_bus).__name__,
    )
    return StoreBundle(
        checkpoint=checkpoint,
        circuit_breaker=circuit_breaker,
        episodic=episodic,
        knowledge_graph=knowledge_graph,
        approval=approval,
        event_bus=event_bus,
    )


def _build_knowledge_graph(neo4j_url: str | None) -> KnowledgeGraphBase:
    if not neo4j_url:
        return NullKnowledgeGraph()
    user = os.environ.get("NEO4J_USER")
    password = os.environ.get("NEO4J_PASSWORD")
    if not user or not password:
        raise ValueError(
            "NEO4J_USER and NEO4J_PASSWORD must be set when NEO4J_URL is configured"
        )
    return Neo4jKnowledgeGraph(neo4j_url, (user, password))
