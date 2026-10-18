from __future__ import annotations

from dataclasses import dataclass, field

from harness_core._store_factory import StoreBundle
from harness_core.logger import get_logger

logger = get_logger(__name__)


@dataclass
class HealthStatus:
    liveness: bool
    readiness: bool
    checks: dict[str, bool] = field(default_factory=dict)

    def as_dict(self) -> dict:
        return {
            "liveness": self.liveness,
            "readiness": self.readiness,
            "checks": self.checks,
        }


class HealthChecker:
    """Liveness = process up. Readiness = all configured backing stores reachable."""

    def __init__(self, stores: StoreBundle) -> None:
        self._stores = stores

    async def check(self) -> HealthStatus:
        checks = await self._probe_stores()
        readiness = all(checks.values())
        status = HealthStatus(liveness=True, readiness=readiness, checks=checks)
        if not readiness:
            logger.warning(
                "health_check_degraded",
                failed=[k for k, v in checks.items() if not v],
            )
        return status

    def liveness(self) -> bool:
        return True

    async def readiness(self) -> bool:
        checks = await self._probe_stores()
        return all(checks.values())

    async def _probe_stores(self) -> dict[str, bool]:
        s = self._stores
        results = {}
        for name, store in [
            ("checkpoint", s.checkpoint),
            ("circuit_breaker", s.circuit_breaker),
            ("episodic", s.episodic),
            ("knowledge_graph", s.knowledge_graph),
            ("approval", s.approval),
            ("event_bus", s.event_bus),
        ]:
            try:
                results[name] = await store.ready()
            except Exception:  # noqa: BLE001
                results[name] = False
        return results
