"""Run result and stop reasons. Only a natural end is 'completed'; every limit or gate stop is not a success."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from harness_core.kernel.contracts import ToolCall

COMPLETED = "completed"
STOPPED = "stopped"
AWAITING_APPROVAL = "awaiting_approval"
VERIFY_FAILED = "verify_failed"

NO_TOOL_CALLS = "no_tool_calls"
MAX_STEPS = "max_steps"
MAX_COST = "max_cost"
MAX_TOKENS = "max_tokens"
WALL_CLOCK = "wall_clock"
MALFORMED = "malformed_replies"
STUCK_ABORT = "stuck_abort"
APPROVAL_REQUIRED = "approval_required"
APPROVAL_INVALID = "approval_invalid"
APPROVAL_EXPIRED = "approval_expired"
VERIFIED = "verified"
VERIFY_EXHAUSTED = "verify_retries_exhausted"


@dataclass
class PendingApproval:
    """Saved state for a run stopped at an 'ask': the call awaiting a decision and the calls queued behind it."""

    request_id: str
    call_hash: str
    call: ToolCall
    rest: list[ToolCall] = field(default_factory=list)


@dataclass
class ApprovalRecord:
    """Every approval the run raised, kept so compaction and checkpoints protect the exact call (by id and hash)."""

    request_id: str
    call_id: str
    call_hash: str
    state: str = "pending"


@dataclass
class RunResult:
    run_id: str
    status: str
    stop_reason: str
    steps: int = 0
    cost: float = 0.0
    tokens_in: int = 0
    tokens_out: int = 0
    tool_attempts: int = 0
    tools_called: list[str] = field(default_factory=list)
    messages: list[Mapping[str, Any]] = field(default_factory=list)
    actor: str = "agent"
    trace_seq: int = 0
    pending: PendingApproval | None = None
    verify_attempts: int = 0
    approvals: list[ApprovalRecord] = field(default_factory=list)
    verify_exit: int | None = None  # last verify command exit code; None = the gate never ran
    repairs: dict[str, int] = field(
        default_factory=dict
    )  # provider repair kinds applied, counts only

    @property
    def approval_request_id(self) -> str | None:
        return self.pending.request_id if self.pending else None

    @property
    def call_hash(self) -> str | None:
        return self.pending.call_hash if self.pending else None

    @property
    def protected_call_ids(self) -> set[str]:
        return {a.call_id for a in self.approvals if a.state in ("pending", "granted", "consumed")}

    def set_approval_state(self, request_id: str, state: str) -> None:
        for a in self.approvals:
            if a.request_id == request_id:
                a.state = state

    def add_repairs(self, kinds) -> None:
        for k in kinds:
            self.repairs[k] = self.repairs.get(k, 0) + 1

    @property
    def succeeded(self) -> bool:
        return self.status == COMPLETED
