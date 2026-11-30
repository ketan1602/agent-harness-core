"""HealthChecker — liveness always true; readiness reflects store probe results."""

from harness_core._store_factory import StoreBundle
from harness_core.health import HealthChecker
from harness_core.stores.approval import NullApprovalStore
from harness_core.stores.checkpoint import NullCheckpointStore
from harness_core.stores.circuit_breaker import NullCircuitBreaker
from harness_core.stores.episodic import NullEpisodicStore
from harness_core.stores.event_bus import NullAuditEventBus
from harness_core.stores.knowledge_graph import NullKnowledgeGraph


def _null_bundle() -> StoreBundle:
    return StoreBundle(
        checkpoint=NullCheckpointStore(),
        circuit_breaker=NullCircuitBreaker(),
        episodic=NullEpisodicStore(),
        knowledge_graph=NullKnowledgeGraph(),
        approval=NullApprovalStore(),
        event_bus=NullAuditEventBus(),
    )


async def test_liveness_always_true():
    checker = HealthChecker(_null_bundle())
    assert checker.liveness() is True


async def test_readiness_true_when_all_null_stores():
    checker = HealthChecker(_null_bundle())
    assert await checker.readiness() is True


async def test_check_returns_health_status():
    checker = HealthChecker(_null_bundle())
    status = await checker.check()
    assert status.liveness is True
    assert status.readiness is True
    assert "checkpoint" in status.checks


async def test_check_as_dict_has_expected_keys():
    checker = HealthChecker(_null_bundle())
    status = await checker.check()
    d = status.as_dict()
    assert set(d.keys()) == {"liveness", "readiness", "checks"}


async def test_readiness_false_when_store_fails():
    class _FailingStore(NullCheckpointStore):
        async def ready(self) -> bool:
            return False

    bundle = _null_bundle()
    bundle.checkpoint = _FailingStore()
    checker = HealthChecker(bundle)
    assert await checker.readiness() is False
