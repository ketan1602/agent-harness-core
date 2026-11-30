"""Checkpoints: serialisable run state saved to the caller's CheckpointStore. Content lives in the store, never in the trace.
The state record holds a reference to the saved messages plus counters, remaining limits, pending approval and verify state."""

from __future__ import annotations

import json
from dataclasses import asdict
from typing import Any

from harness_core.kernel.contracts import ToolCall
from harness_core.kernel.loop import result as r
from harness_core.kernel.loop.limits import Limits


class InMemoryCheckpointStore:
    """Round-trips through JSON so anything stored is provably serialisable."""

    def __init__(self) -> None:
        self._data: dict[str, str] = {}

    def put(self, key: str, payload: dict[str, Any]) -> None:
        self._data[key] = json.dumps(payload, default=str)

    def get(self, key: str) -> dict[str, Any]:
        return json.loads(self._data[key])

    def latest(self, run_id: str) -> str | None:
        keys = [k for k in self._data if k.startswith(f"{run_id}/state/")]
        return max(keys, key=lambda k: int(k.rsplit("/", 1)[1]), default=None)


def _pending(p: r.PendingApproval | None) -> dict[str, Any] | None:
    return (
        None
        if p is None
        else {
            "request_id": p.request_id,
            "call_hash": p.call_hash,
            "call": p.call.model_dump(),
            "rest": [c.model_dump() for c in p.rest],
        }
    )


def save(store, res: r.RunResult, limits: Limits) -> str:
    n = res.steps * 1000 + len(res.messages)  # monotonic per run; keys sort numerically
    msgs_ref = f"{res.run_id}/messages/{n}"
    store.put(msgs_ref, {"messages": list(res.messages)})
    remaining = {
        "steps": limits.max_steps - res.steps,
        "cost": limits.max_cost - res.cost,
        "tokens": limits.max_tokens - res.tokens_in - res.tokens_out,
    }
    state = {
        "run_id": res.run_id,
        "actor": res.actor,
        "messages_ref": msgs_ref,
        "steps": res.steps,
        "cost": res.cost,
        "tokens_in": res.tokens_in,
        "tokens_out": res.tokens_out,
        "tool_attempts": res.tool_attempts,
        "tools_called": res.tools_called,
        "trace_seq": res.trace_seq,
        "limits_remaining": remaining,
        "pending": _pending(res.pending),
        "approvals": [asdict(a) for a in res.approvals],
        "verify_attempts": res.verify_attempts,
        "verify_exit": res.verify_exit,
    }
    ref = f"{res.run_id}/state/{n}"
    store.put(ref, state)
    return ref


def restore(store, ref: str) -> r.RunResult:
    s = store.get(ref)
    p = s["pending"]
    pending = (
        r.PendingApproval(
            p["request_id"],
            p["call_hash"],
            ToolCall(**p["call"]),
            [ToolCall(**c) for c in p["rest"]],
        )
        if p
        else None
    )
    status, reason = (
        (r.AWAITING_APPROVAL, r.APPROVAL_REQUIRED) if pending else (r.STOPPED, "resumed")
    )
    return r.RunResult(
        s["run_id"],
        status,
        reason,
        s["steps"],
        s["cost"],
        s["tokens_in"],
        s["tokens_out"],
        s["tool_attempts"],
        s["tools_called"],
        store.get(s["messages_ref"])["messages"],
        s["actor"],
        s["trace_seq"],
        pending,
        s["verify_attempts"],
        [r.ApprovalRecord(**a) for a in s["approvals"]],
        s["verify_exit"],
    )
