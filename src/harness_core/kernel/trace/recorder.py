"""Recorder store for replay of tool results and the model's tool-call requests.

Separate from the shared trace (decision D5): it follows the eval-store rule, so it is off unless
HARNESS_EVAL_RECORD=1, a caller supplies the path, values are redacted by scrub_text before they
are written, and it holds tool calls, results and usage only, never prompt or reply text. Keep it
out of shared traces and tickets.
"""

from __future__ import annotations

import json
import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from harness_core.kernel.approvals import full_call_hash
from harness_core.kernel.contracts import ToolCall
from harness_core.kernel.scrub import scrub_text

ENV_FLAG = "HARNESS_EVAL_RECORD"


def redact(value: Any) -> Any:
    if isinstance(value, str):
        return scrub_text(value)
    if isinstance(value, Mapping):
        return {k: redact(v) for k, v in value.items()}
    return [redact(v) for v in value] if isinstance(value, (list, tuple)) else value


class ToolResultRecorder:
    def __init__(self, path: Path | str, run_id: str) -> None:
        if os.environ.get(ENV_FLAG) != "1":
            raise RuntimeError(
                f"record/replay storage is eval-store only; set {ENV_FLAG}=1 to enable"
            )
        self._path, self.run_id = Path(path), run_id

    def write(self, kind: str, **fields: Any) -> None:
        row = {"run_id": self.run_id, "kind": kind, **redact(fields)}
        with self._path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, default=str) + "\n")


class RecordingProvider:
    """Wraps the live provider; stores only the tool calls it asked for and its usage, then
    returns the reply unchanged."""

    def __init__(self, inner, recorder: ToolResultRecorder) -> None:
        self._inner, self._rec = inner, recorder

    def complete(self, messages, tools):
        reply = self._inner.complete(messages, tools)
        if isinstance(reply, Mapping):
            calls = [
                {"name": c.get("name"), "arguments": c.get("arguments", {}), "id": c.get("id")}
                for c in reply.get("tool_calls") or ()
            ]
            self._rec.write("model_reply", tool_calls=calls, usage=reply.get("usage") or {})
        return reply


class _RecordingTool:
    def __init__(self, inner, recorder: ToolResultRecorder) -> None:
        self._inner, self._rec = inner, recorder
        self.name, self.risk, self.idempotent = inner.name, inner.risk, inner.idempotent

    def run(self, arguments):
        call = ToolCall(id="-", name=self.name, arguments=dict(arguments))
        base = {"tool": self.name, "args_hash": full_call_hash(call)}
        try:
            result = self._inner.run(arguments)
        except Exception as exc:
            self._rec.write("tool_result", exception=type(exc).__name__, message=str(exc), **base)
            raise
        self._rec.write("tool_result", result=result.model_dump(), **base)
        return result


class RecordingRegistry:
    def __init__(self, inner, recorder: ToolResultRecorder) -> None:
        self._inner, self._rec, self._seen = inner, recorder, set()

    def get(self, name):
        tool = self._inner.get(name)
        if tool is None:
            return None
        if name not in self._seen:
            self._seen.add(name)
            self._rec.write("tool_meta", tool=name, risk=str(tool.risk), idempotent=tool.idempotent)
        return _RecordingTool(tool, self._rec)

    def specs(self):
        specs = self._inner.specs()
        self._rec.write("specs", specs=list(specs))
        return specs
