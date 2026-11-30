"""Trace reader and replay: rebuild a run's trajectory from the trace alone (structure, not content)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from harness_core.kernel.contracts import TraceEvent


@dataclass
class CallRecord:
    step: int
    name: str
    args_hash: str
    decision: str = ""
    result_status: str = ""
    result_hash: str = ""
    attempts: int = 0


@dataclass
class Trajectory:
    run_id: str
    calls: list[CallRecord] = field(default_factory=list)
    status: str = ""
    stop_reason: str = ""
    steps: int = 0
    events: int = 0


def read_trace(path: Path | str, run_id: str | None = None) -> list[TraceEvent]:
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    events = [TraceEvent.model_validate_json(line) for line in lines if line.strip()]
    events = [e for e in events if run_id is None or e.run_id == run_id]
    if [e.seq for e in events] != sorted({e.seq for e in events}):
        raise ValueError("trace seq is not strictly increasing")
    return events


def _on_call(t: Trajectory, f: dict) -> None:
    t.calls.append(
        CallRecord(int(f["step"]), str(f["tool"]), str(f["args_hash"]), str(f["decision"]))
    )


def _on_result(t: Trajectory, f: dict) -> None:
    c = t.calls[-1]
    c.result_status, c.result_hash, c.attempts = (
        str(f["status"]),
        str(f["result_hash"]),
        int(f["attempts"]),
    )


def _on_stop(t: Trajectory, f: dict) -> None:
    t.status, t.stop_reason, t.steps = str(f["status"]), str(f["stop_reason"]), int(f["steps"])


_HANDLERS = {"tool_call": _on_call, "tool_result": _on_result, "run_stopped": _on_stop}


def replay(events: list[TraceEvent]) -> Trajectory:
    if not events:
        raise ValueError("empty trace")
    t = Trajectory(run_id=events[0].run_id, events=len(events))
    for e in events:
        handler = _HANDLERS.get(e.kind)
        if handler:
            handler(t, e.fields)
    return t
