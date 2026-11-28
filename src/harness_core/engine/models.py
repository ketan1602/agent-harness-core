"""Frozen records. Structure, hashes and references only: no prompt, reply or secret fields."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Budget:
    max_steps: int | None = None
    max_tokens: int | None = None
    max_cost: float | None = None
    max_wall_s: float | None = None


@dataclass(frozen=True)
class Usage:
    steps: int = 0
    tokens: int = 0
    cost: float = 0.0


@dataclass(frozen=True)
class Run:
    run_id: str
    owner: str
    actor: str
    workflow_hash: str
    state: str = "queued"
    reason: str = ""
    parent_run_id: str | None = None
    depth: int = 0
    budget: Budget = Budget()
    usage: Usage = Usage()
    deadline_at: float | None = None
    cancel_requested_at: float | None = None
    dedupe_key: str | None = None
    caller: str | None = (
        None  # authenticated subject that asked for the run (API) or the trigger that fired it
    )
    correlation_id: str | None = None  # flows from the caller through every log line about this run
    epoch: int = 0
    created_at: float = 0.0
    updated_at: float = 0.0

    @property
    def trace_id(self) -> str:
        return self.run_id


@dataclass(frozen=True)
class Step:
    run_id: str
    seq: int
    name: str
    idempotency_key: str
    idempotent: bool
    state: str = "started"  # started | completed | failed
    result_ref: str | None = None
    result_hash: str | None = None
    attempt: int = 1
    error_code: str = ""
    started_at: float = 0.0
    finished_at: float | None = None


@dataclass(frozen=True)
class Wait:
    wait_id: str
    run_id: str
    kind: str  # approval | event | timer | child
    target: str
    request_id: str | None = None
    timeout_at: float | None = None
    policy: str = "escalate"  # fail | escalate | continue_with_default
    state: str = "pending"  # pending | released | rejected | timed_out
    decision: str | None = None
    approver: str | None = None
    created_at: float = 0.0


@dataclass(frozen=True)
class Signal:
    signal_id: str
    run_id: str
    name: str
    payload_ref: str | None = None
    delivered: bool = False
    received_at: float = 0.0


@dataclass(frozen=True)
class Timer:
    timer_id: str
    run_id: str
    due_at: float
    purpose: str  # wait_timeout | deadline | cancel_grace
    fired: bool = False


@dataclass(frozen=True)
class Lease:
    run_id: str
    worker_id: str
    epoch: int
    expires_at: float
