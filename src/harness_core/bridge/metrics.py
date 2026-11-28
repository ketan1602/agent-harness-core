"""Bridge counters over the engine's Metrics port. Labels are codes; never content."""

from harness_core.engine.ports import Metrics


class BridgeMetrics:
    def __init__(self, metrics: Metrics) -> None:
        self._m = metrics

    def segment_started(self) -> None:
        self._m.incr("bridge_segments_started_total")

    def segment_completed(self, outcome: str) -> None:
        self._m.incr("bridge_segments_completed_total", outcome=outcome)

    def segment_failed(self, error_type: str) -> None:
        self._m.incr("bridge_segments_failed_total", error_type=error_type)

    def approval_waited(self) -> None:
        self._m.incr("bridge_approvals_waited_total")

    def approval_resumed(self, outcome: str) -> None:
        self._m.incr("bridge_approvals_resumed_total", outcome=outcome)

    def approval_rounds_exceeded(self) -> None:
        self._m.incr("bridge_approval_rounds_exceeded_total")

    def crash_resumed(self) -> None:
        self._m.incr("bridge_crash_resumes_total")
