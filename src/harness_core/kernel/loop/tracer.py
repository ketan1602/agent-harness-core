"""Builds sequenced TraceEvents onto a Telemetry. Always on: there is no filter or off switch."""

from __future__ import annotations

from harness_core.kernel.contracts import TraceEvent
from harness_core.kernel.loop.limits import Clock
from harness_core.kernel.protocols import Telemetry


class Tracer:
    def __init__(self, telemetry: Telemetry, run_id: str, clock: Clock, start_seq: int = 0) -> None:
        self._telemetry, self.run_id, self._clock, self.seq = telemetry, run_id, clock, start_seq

    def emit(self, kind: str, **fields: str | float | bool | None) -> None:
        self._telemetry.emit(
            TraceEvent(run_id=self.run_id, seq=self.seq, ts=self._clock(), kind=kind, fields=fields)
        )
        self.seq += 1

    def count(self, name: str, **labels: str) -> None:
        self._telemetry.count(name, 1, **labels)
