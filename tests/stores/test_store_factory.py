"""StoreBundle factory — config-driven activation via env vars."""

import pytest

from harness_core._store_factory import StoreBundle, build_stores
from harness_core.stores.checkpoint import NullCheckpointStore, PostgresCheckpointStore
from harness_core.stores.circuit_breaker import NullCircuitBreaker, RedisCircuitBreaker
from harness_core.stores.episodic import NullEpisodicStore, QdrantEpisodicStore
from harness_core.stores.event_bus import NullAuditEventBus, RabbitMQAuditEventBus
from harness_core.stores.knowledge_graph import NullKnowledgeGraph


def test_build_stores_all_null_when_no_env_vars(monkeypatch):
    for key in ("POSTGRES_URL", "REDIS_URL", "QDRANT_URL", "NEO4J_URL", "RABBITMQ_URL"):
        monkeypatch.delenv(key, raising=False)

    bundle = build_stores()

    assert isinstance(bundle.checkpoint, NullCheckpointStore)
    assert isinstance(bundle.circuit_breaker, NullCircuitBreaker)
    assert isinstance(bundle.episodic, NullEpisodicStore)
    assert isinstance(bundle.knowledge_graph, NullKnowledgeGraph)
    assert isinstance(bundle.event_bus, NullAuditEventBus)


def test_build_stores_postgres_activates_checkpoint(monkeypatch):
    monkeypatch.setenv("POSTGRES_URL", "postgresql://user:pass@localhost/db")
    for key in ("REDIS_URL", "QDRANT_URL", "NEO4J_URL", "RABBITMQ_URL"):
        monkeypatch.delenv(key, raising=False)

    bundle = build_stores()

    assert isinstance(bundle.checkpoint, PostgresCheckpointStore)
    assert isinstance(bundle.circuit_breaker, NullCircuitBreaker)


def test_build_stores_redis_activates_circuit_breaker(monkeypatch):
    monkeypatch.setenv("REDIS_URL", "redis://localhost:6379")
    for key in ("POSTGRES_URL", "QDRANT_URL", "NEO4J_URL", "RABBITMQ_URL"):
        monkeypatch.delenv(key, raising=False)

    bundle = build_stores()

    assert isinstance(bundle.circuit_breaker, RedisCircuitBreaker)


def test_build_stores_qdrant_activates_episodic(monkeypatch):
    monkeypatch.setenv("QDRANT_URL", "http://localhost:6333")
    for key in ("POSTGRES_URL", "REDIS_URL", "NEO4J_URL", "RABBITMQ_URL"):
        monkeypatch.delenv(key, raising=False)

    bundle = build_stores()

    assert isinstance(bundle.episodic, QdrantEpisodicStore)


def test_build_stores_rabbitmq_activates_event_bus(monkeypatch):
    monkeypatch.setenv("RABBITMQ_URL", "amqp://guest:guest@localhost/")
    for key in ("POSTGRES_URL", "REDIS_URL", "QDRANT_URL", "NEO4J_URL"):
        monkeypatch.delenv(key, raising=False)

    bundle = build_stores()

    assert isinstance(bundle.event_bus, RabbitMQAuditEventBus)


def test_build_stores_neo4j_without_credentials_raises(monkeypatch):
    monkeypatch.setenv("NEO4J_URL", "bolt://localhost:7687")
    monkeypatch.delenv("NEO4J_USER", raising=False)
    monkeypatch.delenv("NEO4J_PASSWORD", raising=False)
    for key in ("POSTGRES_URL", "REDIS_URL", "QDRANT_URL", "RABBITMQ_URL"):
        monkeypatch.delenv(key, raising=False)

    with pytest.raises(ValueError, match="NEO4J_USER"):
        build_stores()


def test_store_bundle_is_dataclass():
    from harness_core.stores.approval import NullApprovalStore
    from harness_core.stores.checkpoint import NullCheckpointStore
    from harness_core.stores.circuit_breaker import NullCircuitBreaker
    from harness_core.stores.episodic import NullEpisodicStore
    from harness_core.stores.event_bus import NullAuditEventBus
    from harness_core.stores.knowledge_graph import NullKnowledgeGraph

    bundle = StoreBundle(
        checkpoint=NullCheckpointStore(),
        circuit_breaker=NullCircuitBreaker(),
        episodic=NullEpisodicStore(),
        knowledge_graph=NullKnowledgeGraph(),
        approval=NullApprovalStore(),
        event_bus=NullAuditEventBus(),
    )
    assert bundle.checkpoint is not None
