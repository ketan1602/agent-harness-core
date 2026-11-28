"""Deterministic replay from a recorder store.

A fake provider replays the recorded tool-call requests and a fake registry replays the recorded
tool results. Nothing live is reachable. Any divergence (different arguments, an unrecorded tool
run, an exhausted script) raises ReplayMismatch instead of improvising.
"""

from __future__ import annotations

import json
from collections import defaultdict, deque
from pathlib import Path

from harness_core.kernel.approvals import full_call_hash
from harness_core.kernel.contracts import RiskTier, ToolCall, ToolResult
from harness_core.kernel.loop import RetryableToolError


class ReplayMismatch(Exception):
    """The replayed run asked for something the recording does not contain."""


def load_store(path: Path | str, run_id: str | None = None) -> list[dict]:
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    rows = [json.loads(line) for line in lines if line.strip()]
    return [r for r in rows if run_id is None or r["run_id"] == run_id]


class ReplayProvider:
    def __init__(self, replies: list[dict]) -> None:
        self._replies = deque(replies)

    def complete(self, messages, tools):
        if not self._replies:
            raise ReplayMismatch("recorded model replies exhausted")
        row = self._replies.popleft()
        calls = [{k: v for k, v in c.items() if v is not None} for c in row["tool_calls"]]
        return {"content": "", "tool_calls": calls, "usage": row["usage"]}


class ReplayTool:
    def __init__(self, name: str, risk: str, idempotent: bool, results: deque) -> None:
        self.name, self.risk, self.idempotent = name, RiskTier(risk), idempotent
        self._results = results

    def run(self, arguments):
        if not self._results:
            raise ReplayMismatch(f"tool '{self.name}' ran more often than recorded")
        row = self._results.popleft()
        call = ToolCall(id="-", name=self.name, arguments=dict(arguments))
        if row["args_hash"] != full_call_hash(call):
            raise ReplayMismatch(
                f"tool '{self.name}' called with arguments that differ from the recording"
            )
        if "exception" in row:
            kind = RetryableToolError if row["exception"] == "RetryableToolError" else RuntimeError
            raise kind(row["message"])
        return ToolResult(**row["result"])


class ReplayRegistry:
    def __init__(self, tools: dict[str, ReplayTool], specs: list) -> None:
        self._tools, self._specs = tools, specs

    def get(self, name):
        return self._tools.get(name)

    def specs(self):
        return self._specs


def replay_parts(rows: list[dict]) -> tuple[ReplayProvider, ReplayRegistry]:
    results: dict[str, deque] = defaultdict(deque)
    for row in rows:
        if row["kind"] == "tool_result":
            results[row["tool"]].append(row)
    tools = {
        r["tool"]: ReplayTool(r["tool"], r["risk"], r["idempotent"], results[r["tool"]])
        for r in rows
        if r["kind"] == "tool_meta"
    }
    specs = next((r["specs"] for r in rows if r["kind"] == "specs"), [])
    return ReplayProvider([r for r in rows if r["kind"] == "model_reply"]), ReplayRegistry(
        tools, specs
    )
