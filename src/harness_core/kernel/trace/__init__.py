"""Trace package: in-memory telemetry, JSONL dev writer, reader, replay, record/replay store and
regression-case generation. No prompt or reply content in the shared trace (decision D5)."""

from harness_core.kernel.trace.content import ContentRecorder
from harness_core.kernel.trace.memory import InMemoryTelemetry
from harness_core.kernel.trace.playback import (
    ReplayMismatch,
    ReplayProvider,
    ReplayRegistry,
    ReplayTool,
    load_store,
    replay_parts,
)
from harness_core.kernel.trace.recorder import (
    RecordingProvider,
    RecordingRegistry,
    ToolResultRecorder,
    redact,
)
from harness_core.kernel.trace.regression import case_from_trace, dump_suite, suite_doc
from harness_core.kernel.trace.replay import CallRecord, Trajectory, read_trace, replay
from harness_core.kernel.trace.writer import JsonlTraceWriter

__all__ = [
    "CallRecord",
    "ContentRecorder",
    "InMemoryTelemetry",
    "JsonlTraceWriter",
    "RecordingProvider",
    "RecordingRegistry",
    "ReplayMismatch",
    "ReplayProvider",
    "ReplayRegistry",
    "ReplayTool",
    "ToolResultRecorder",
    "Trajectory",
    "case_from_trace",
    "dump_suite",
    "load_store",
    "read_trace",
    "redact",
    "replay",
    "replay_parts",
    "suite_doc",
]
