from __future__ import annotations


class ApprovalRequiredSignal(Exception):
    """Raised inside a graph node when a human gate must be crossed before proceeding.

    The harness catches this, persists an ApprovalRecord, and returns a
    HarnessResult(awaiting_approval=True).  Call harness.resume(run_id, gate_id)
    after the approval decision is recorded.
    """

    def __init__(self, gate_id: str, prompt: str) -> None:
        self.gate_id = gate_id
        self.prompt = prompt
        super().__init__(f"Approval required [{gate_id}]: {prompt}")
