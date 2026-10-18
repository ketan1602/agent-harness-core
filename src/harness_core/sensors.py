from __future__ import annotations

import inspect
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from harness_core.logger import get_logger

logger = get_logger(__name__)


@dataclass
class SensorResult:
    name: str
    passed: bool
    evidence: str

    def as_dict(self) -> dict:
        return {"name": self.name, "passed": self.passed, "evidence": self.evidence}


class SensorRunner:
    """Turns vague quality into evidence.

    Sensors run after output validation and before the run is marked
    complete.  Each sensor is a callable that receives the validated output
    and returns True (passed) or False/raises (failed).

    Evidence replaces trust: the model cannot self-certify completion —
    sensors do.  A failed sensor does not raise; it adds a failing
    SensorResult to HarnessResult.sensor_results so the caller can decide
    whether to accept or retry.

    Usage:
        sensors = SensorRunner()

        @sensors.register("word_count_under_200")
        def check_words(output):
            return len(output.summary.split()) <= 200

        harness = AgentHarness(..., sensors=sensors)
    """

    def __init__(self) -> None:
        self._sensors: list[tuple[str, Callable]] = []

    def register(self, name: str) -> Callable:
        def decorator(fn: Callable) -> Callable:
            self._sensors.append((name, fn))
            return fn
        return decorator

    async def run_all(self, output: Any) -> list[SensorResult]:
        results = []
        for name, fn in self._sensors:
            try:
                passed = (
                    await fn(output)
                    if inspect.iscoroutinefunction(fn)
                    else fn(output)
                )
                results.append(SensorResult(name=name, passed=bool(passed),
                                             evidence="passed" if passed else "assertion failed"))
            except Exception as exc:  # noqa: BLE001
                results.append(SensorResult(name=name, passed=False, evidence=str(exc)))
            logger.info("sensor_result", name=name, passed=results[-1].passed)
        return results

    def sensors_passed(self, results: list[SensorResult]) -> bool:
        return all(r.passed for r in results)
