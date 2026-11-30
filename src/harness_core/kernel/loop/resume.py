"""Resuming a run: from a saved checkpoint, or from a stop at awaiting_approval.
A mixin over the loop's per-run state (tracer, approvals, checkpoint store)."""

from __future__ import annotations

from harness_core.kernel.loop import checkpoint
from harness_core.kernel.loop import result as r


class ResumeMixin:
    def resume_from(self, ref: str) -> r.RunResult:
        """Continue a run from a saved checkpoint (e.g. after a crash). A run awaiting approval goes through resume()."""
        res = checkpoint.restore(self._checkpoints, ref)
        if res.pending is not None:
            self._bind(res)
            return self.resume(res)
        self._bind(res)
        self._tracer.emit("run_resumed", steps=res.steps)
        return self._finish(res, self._loop(res))

    def resume(self, res: r.RunResult) -> r.RunResult:
        """Continue a run stopped at awaiting_approval. Still pending: returned unchanged. Denied: the call fails and the run goes on. Expired: the call is recorded as failed, never executed, and the run stops with approval_expired.
        Granted: the exact call executes once (hash-bound, single use); a missing, replayed or mismatched grant stops the run unexecuted."""
        pend = res.pending
        if pend is None or self._approvals is None:
            raise ValueError("run is not awaiting approval")
        state = self._approvals.status(pend.request_id).status
        if state == "pending":
            return res
        self._bind(res)
        res.pending = None
        res.set_approval_state(pend.request_id, state)
        self._tracer.emit("approval_resumed", request_id=pend.request_id, outcome=state)
        self._tracer.count("approvals_resumed", outcome=state)
        if state == "denied":
            denied = {
                "role": "tool",
                "tool_call_id": pend.call.id,
                "content": "denied by approver",
                "is_error": True,
            }
            self._add(res, denied)
            return self._finish(res, self._run_calls(res, pend.rest) or self._loop(res))
        if state == "expired":
            expired = {
                "role": "tool",
                "tool_call_id": pend.call.id,
                "content": "approval expired; call not executed",
                "is_error": True,
            }
            self._add(res, expired)
            return self._finish(res, (r.STOPPED, r.APPROVAL_EXPIRED))
        if not self._approvals.consume(pend.request_id, pend.call):
            self._tracer.emit(
                "approval_invalid", request_id=pend.request_id, call_hash=pend.call_hash
            )
            return self._finish(res, (r.STOPPED, r.APPROVAL_INVALID))
        stop = self._run_calls(res, [pend.call, *pend.rest], approved_id=pend.call.id)
        return self._finish(res, stop or self._loop(res))
