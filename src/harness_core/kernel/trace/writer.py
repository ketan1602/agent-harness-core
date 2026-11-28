"""Append-only JSONL trace writer for development. One event per line; seq must increase strictly."""

from __future__ import annotations

from pathlib import Path

from harness_core.kernel.contracts import TraceEvent
from harness_core.logger import get_logger

log = get_logger(__name__)


class JsonlTraceWriter:
    def __init__(self, path: Path | str) -> None:
        self._path = Path(path)
        self._last_seq: dict[str, int] = {}
        self._counters: dict[str, int] = {}

    def emit(self, event: TraceEvent) -> None:
        if event.seq <= self._last_seq.get(event.run_id, -1):
            raise ValueError(f"trace seq must increase: run={event.run_id} seq={event.seq}")
        with self._path.open("a", encoding="utf-8") as fh:  # append only, never truncate
            fh.write(event.model_dump_json() + "\n")
        self._last_seq[event.run_id] = event.seq

    def count(self, name: str, value: int = 1, **labels: str) -> None:
        self._counters[name] = self._counters.get(name, 0) + value
        log.debug("counter", name=name, value=value, **labels)
