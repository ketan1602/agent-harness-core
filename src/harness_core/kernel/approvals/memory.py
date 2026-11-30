"""Approvals port helpers and an in-memory implementation.

A grant is single-use and bound to the exact call hash (approval integrity floor).
"""

from __future__ import annotations

import hashlib
import itertools
import json

from harness_core.kernel.contracts import ApprovalRequest, ToolCall


class ApprovalRefused(Exception):
    """The decision was refused: self-approval, empty approver, or an already decided request."""


def full_call_hash(call: ToolCall) -> str:
    canonical = json.dumps(call.arguments, sort_keys=True, default=str)
    return hashlib.sha256(f"{call.name}\0{canonical}".encode()).hexdigest()


class InMemoryApprovals:
    def __init__(self) -> None:
        self._reqs: dict[str, ApprovalRequest] = {}
        self._ids = itertools.count(1)

    def request(self, run_id: str, call: ToolCall, actor: str) -> ApprovalRequest:
        req = ApprovalRequest(
            id=f"r{next(self._ids)}",
            run_id=run_id,
            tool=call.name,
            call_id=call.id,
            call_hash=full_call_hash(call),
            actor=actor,
        )
        self._reqs[req.id] = req
        return req

    def status(self, request_id: str) -> ApprovalRequest:
        return self._reqs[request_id]

    def decide(self, request_id: str, approver: str, granted: bool) -> ApprovalRequest:
        req = self._reqs[request_id]
        if not approver or approver == req.actor:
            raise ApprovalRefused("the approver must be an identity other than the run's actor")
        if req.status != "pending":
            raise ApprovalRefused(f"request already {req.status}")
        update = {"status": "granted" if granted else "denied", "approver": approver}
        self._reqs[request_id] = req.model_copy(update=update)
        return self._reqs[request_id]

    def consume(self, request_id: str, call: ToolCall) -> bool:
        """True once, only for a granted request whose hash matches this exact call."""
        req = self._reqs.get(request_id)
        if req is None or req.status != "granted" or req.call_hash != full_call_hash(call):
            return False
        self._reqs[request_id] = req.model_copy(update={"status": "consumed"})
        return True
