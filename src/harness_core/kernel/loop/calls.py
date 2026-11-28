"""Tool-call handling for AgentLoop: stuck detection, execution, result recording, approval requests.
A mixin over the loop's per-run state (tracer, executor, stuck detector, approvals)."""

from __future__ import annotations

from harness_core.kernel.contracts import ToolCall
from harness_core.kernel.loop import result as r
from harness_core.kernel.loop.executor import result_fields
from harness_core.kernel.loop.limits import call_hash
from harness_core.kernel.loop.untrusted import tool_data

_WARNING = {
    "role": "user",
    "content": "Notice: you repeated an identical tool call several times. Try a different approach.",
}
_STUCK_STOPS = {
    "abort": (r.STOPPED, r.STUCK_ABORT),
    "ask": (r.AWAITING_APPROVAL, r.APPROVAL_REQUIRED),
}


class CallsMixin:
    def _run_calls(
        self, res: r.RunResult, calls: list[ToolCall], approved_id: str | None = None
    ) -> tuple[str, str] | None:
        for i, call in enumerate(calls):
            stop = self._handle(res, call, approved=call.id == approved_id)
            if stop:
                if res.pending:
                    res.pending.rest = list(calls[i + 1 :])
                return stop
        return None

    def _await(self, res: r.RunResult, call: ToolCall) -> tuple[str, str]:
        if self._approvals is not None:
            req = self._approvals.request(res.run_id, call, res.actor)
            res.pending = r.PendingApproval(req.id, req.call_hash, call)
            res.approvals.append(r.ApprovalRecord(req.id, call.id, req.call_hash))
            self._tracer.emit(
                "approval_requested", request_id=req.id, call_hash=req.call_hash, tool=call.name
            )
            self._tracer.count("approvals_requested", tool=call.name)
        return r.AWAITING_APPROVAL, r.APPROVAL_REQUIRED

    def _on_stuck(self, res: r.RunResult, call: ToolCall, h: str) -> tuple[str, str] | None:
        response = self._stuck_now.response
        self._tracer.emit("stuck", response=response, tool=call.name, args_hash=h)
        stop = _STUCK_STOPS.get(response)
        if stop is None:
            self._add(res, dict(_WARNING))
        return stop

    def _handle(
        self, res: r.RunResult, call: ToolCall, approved: bool = False
    ) -> tuple[str, str] | None:
        h = call_hash(call)
        if self._stuck_now.observe(call):
            stop = self._on_stuck(res, call, h)
            if stop:
                return stop
        out = self._exec.execute(call, approved)
        size = len(str(call.arguments))
        self._tracer.emit(
            "tool_call",
            step=res.steps,
            tool=call.name,
            args_hash=h,
            args_size=size,
            decision=out.decision,
        )
        self._tracer.emit("tool_result", attempts=out.attempts, **result_fields(out.result))
        if out.decision == "ask":
            return self._await(res, call)
        res.tools_called.append(call.name)
        res.tool_attempts += out.attempts
        body = out.result.error if out.result.failed else out.result.content
        message = {
            "role": "tool",
            "tool_call_id": call.id,
            "content": tool_data(body, call.id),
            "is_error": out.result.failed,
        }
        self._add(res, message)
        return None
