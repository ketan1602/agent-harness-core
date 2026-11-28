"""The kernel's Approvals interface on top of the engine's approval wait.

The kernel raises a request (id, call hash) and the bridge opens an engine approval wait whose
target is that request id. A decision is made through the engine (its Approvals port or HTTP
API) and settles the wait; this adapter reads the settled wait, so the kernel `resume` sees
exactly what the engine decided, including the engine's separation-of-duties checks. Grants
keep the kernel semantics: single use (a durable `consumed` flag), bound to the full call
hash, and an expired wait is never grantable. Decisions cannot be made through this object.
"""

from collections.abc import Callable

from harness_core.engine.models import Wait
from harness_core.engine.ports import Engine
from harness_core.kernel.approvals.memory import ApprovalRefused, full_call_hash
from harness_core.kernel.contracts import ApprovalRequest, ToolCall
from harness_core.kernel.protocols import CheckpointStore

from .storeutil import approval_key, digest, read_or_none

_SEP = "\0"
_BY_WAIT_STATE: dict[str, Callable[[Wait], str]] = {
    "pending": lambda wait: "pending",
    "released": lambda wait: "granted" if wait.decision == "approved" else "denied",
    "rejected": lambda wait: "denied",
    "timed_out": lambda wait: "expired",
}


def _fail_closed(wait: Wait) -> str:
    return "denied"


class EngineApprovals:
    """One instance per run: the run id scopes the records and the engine wait lookup."""

    def __init__(self, engine: Engine, store: CheckpointStore, run_id: str) -> None:
        self._engine, self._store, self._run_id = engine, store, run_id

    def request(self, run_id: str, call: ToolCall, actor: str) -> ApprovalRequest:
        call_hash = full_call_hash(call)
        seed = f"{run_id}{_SEP}{call.id}{_SEP}{call_hash}"
        req = ApprovalRequest(
            id=f"apr-{digest(seed, 16)}",  # replay-stable: the same call gets the same id
            run_id=run_id,
            tool=call.name,
            call_id=call.id,
            call_hash=call_hash,
            actor=actor,
        )
        key = approval_key(self._run_id, req.id)
        if read_or_none(self._store, key) is None:
            self._store.put(key, {"request": req.model_dump(), "consumed": False})
        return req

    def status(self, request_id: str) -> ApprovalRequest:
        rec = self._record(request_id)
        req = ApprovalRequest(**rec["request"])
        if rec["consumed"]:
            return req.model_copy(update={"status": "consumed"})
        if rec.get("refused"):
            return req.model_copy(update={"status": "denied"})
        status, approver = self._decision(req)
        return req.model_copy(update={"status": status, "approver": approver})

    def refuse(self, request_id: str) -> None:
        """Record that the call was never executed and can never be granted (round limit)."""
        rec = self._record(request_id)
        self._store.put(approval_key(self._run_id, request_id), {**rec, "refused": True})

    def decide(self, request_id: str, approver: str, granted: bool) -> ApprovalRequest:
        raise ApprovalRefused("decisions are made through the engine, not through the kernel")

    def consume(self, request_id: str, call: ToolCall) -> bool:
        rec = self._record(request_id)
        req = ApprovalRequest(**rec["request"])
        if rec["consumed"] or self._decision(req)[0] != "granted":
            return False
        if req.call_hash != full_call_hash(call):
            return False
        self._store.put(approval_key(self._run_id, request_id), {**rec, "consumed": True})
        return True

    def _record(self, request_id: str) -> dict:
        rec = read_or_none(self._store, approval_key(self._run_id, request_id))
        if rec is None:
            raise KeyError(request_id)
        return rec

    def _decision(self, req: ApprovalRequest) -> tuple[str, str | None]:
        wait = self._engine.get_wait(self._run_id)
        if wait is None or wait.target != req.id:
            return "pending", None  # the engine wait is not open yet
        return _BY_WAIT_STATE.get(wait.state, _fail_closed)(wait), wait.approver
