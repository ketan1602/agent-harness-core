"""In-memory Telemetry for tests and local runs."""

from __future__ import annotations

from collections import Counter

from harness_core.kernel.contracts import TraceEvent


class InMemoryTelemetry:
    def __init__(self) -> None:
        self.events: list[TraceEvent] = []
        self.counters: Counter[str] = Counter()

    def emit(self, event: TraceEvent) -> None:
        self.events.append(event)

    def count(self, name: str, value: int = 1, **labels: str) -> None:
        self.counters[name] += value
