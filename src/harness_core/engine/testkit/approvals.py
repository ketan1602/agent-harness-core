from harness_core.engine.ports import ApprovalStatus


class FakeApprovals:
    """Scripted approvals. script: list of (decision, approver) applied to requests in order."""

    def __init__(self, script: list[tuple[str, str | None]] | None = None) -> None:
        self._script = list(script or [])
        self._status: dict[str, ApprovalStatus] = {}
        self.requests: list[dict] = []
        self._keys: dict[str, str] = {}

    def ask(
        self, run_id: str, actor: str, action_ref: str, idempotency_key: str | None = None
    ) -> str:
        if idempotency_key is not None and idempotency_key in self._keys:
            return self._keys[idempotency_key]
        request_id = f"req-{len(self.requests) + 1}"
        self.requests.append(
            {"request_id": request_id, "run_id": run_id, "actor": actor, "action_ref": action_ref}
        )
        if idempotency_key is not None:
            self._keys[idempotency_key] = request_id
        decision, approver = self._script.pop(0) if self._script else ("pending", None)
        self._status[request_id] = ApprovalStatus(decision, approver)
        return request_id

    def status(self, request_id: str) -> ApprovalStatus:
        return self._status[request_id]

    def resolve(self, request_id: str, decision: str, approver: str | None = None) -> None:
        self._status[request_id] = ApprovalStatus(decision, approver)
