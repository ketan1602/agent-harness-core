"""Ports (typing.Protocols). The engine depends on these, never on other repos."""

from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from .models import Budget, Lease, Run, Signal, Step, Timer, Wait


@dataclass(frozen=True)
class ApprovalStatus:
    decision: str  # pending | approved | denied | expired
    approver: str | None = None


class Clock(Protocol):
    def now(self) -> float: ...


class Approvals(Protocol):
    def ask(
        self, run_id: str, actor: str, action_ref: str, idempotency_key: str | None = None
    ) -> str:
        """Same idempotency_key returns the same request id (no duplicate request)."""

    def status(self, request_id: str) -> ApprovalStatus: ...


class Metrics(Protocol):
    """Counters and observations. Core has no metrics dependency; adapters map these."""

    def incr(self, name: str, value: float = 1, **labels: str) -> None: ...
    def observe(self, name: str, value: float, **labels: str) -> None: ...


class Authority(Protocol):
    def may_start(self, actor: str, workflow_hash: str) -> bool: ...


class Audit(Protocol):
    def emit(self, event: dict) -> None: ...


class Store(Protocol):
    """`epoch` (when given) makes the run write conditional on the run being running at that
    epoch, else StaleEpoch; it then changes only state, reason, epoch and updated_at (never
    usage). `event` is an outbox row written in the same unit of work."""

    def put_run(self, run: Run, epoch: int | None = None, event: dict | None = None) -> None: ...
    def get_run(self, run_id: str) -> Run | None: ...
    def list_runs(self, owner: str | None = None, state: str | None = None) -> list[Run]: ...
    def find_by_dedupe(self, owner: str, key: str) -> Run | None: ...
    def put_step(self, step: Step, epoch: int | None = None) -> None: ...
    def put_step_and_run(self, step: Step, run: Run, epoch: int) -> None:
        """Fenced step write plus the run's usage totals, atomically."""

    def move_run(self, run: Run, epoch: int, from_state: str) -> None:
        """Set state, reason, updated_at if the run is at `epoch` in `from_state`, else
        StaleEpoch."""

    def request_cancel(self, run_id: str, at: float) -> None:
        """Set cancel_requested_at once (first request wins) on a non-terminal run."""

    def list_children(self, run_id: str) -> list[Run]: ...
    def stoppable_runs(self, now: float) -> list[Run]:
        """Non-terminal runs with a cancel request, a passed deadline or a passed max_wall_s."""

    def list_steps(self, run_id: str) -> list[Step]: ...
    def put_wait(self, wait: Wait) -> None: ...
    def put_wait_and_run(
        self,
        wait: Wait,
        run: Run,
        epoch: int,
        from_state: str,
        signal_id: str | None = None,
        event: dict | None = None,
    ) -> None:
        """Atomic: move the run (state, reason, updated_at only) if it is at `epoch` and in
        `from_state` else StaleEpoch; upsert the wait; mark `signal_id` delivered; add `event`
        to the outbox."""

    def get_wait(self, run_id: str) -> Wait | None: ...
    def pending_waits(self) -> list[Wait]: ...
    def put_signal(self, signal: Signal) -> None: ...
    def add_signal(self, signal: Signal) -> bool:
        """Insert unless (run_id, signal_id) exists. False means a duplicate (first one wins)."""

    def list_signals(self, run_id: str) -> list[Signal]: ...
    def put_timer(self, timer: Timer) -> None: ...
    def due_timers(self, now: float) -> list[Timer]: ...
    def put_lease(self, lease: Lease) -> None: ...
    def get_lease(self, run_id: str) -> Lease | None: ...
    def outbox_add(self, event: dict) -> int:
        """Guarded by assert_content_free. Run state changes and cancel requests add their own
        events in the same unit of work as the change (Postgres: trigger; memory: _set_run)."""

    def outbox_pending(self) -> list[dict]:
        """Every event not yet delivered (claimed and rejected ones included)."""

    def outbox_claim(self, now: float, limit: int) -> list[dict]:
        """Take due, unclaimed, live rows (oldest first); each has outbox_id and `attempts`."""

    def outbox_mark_sent(self, outbox_id: int) -> None: ...
    def outbox_fail(self, outbox_id: int, next_at: float, dead: bool = False) -> None:
        """Release the claim, count the attempt, retry at `next_at`; dead = never retry."""

    def outbox_sweep(self, now: float, stale_s: float) -> int:
        """Release claims older than `stale_s` (relay died mid-delivery). Returns the count."""

    def dump(self) -> list[dict]: ...  # every stored record, for content scans


@runtime_checkable
class LeaseStore(Protocol):
    """Optional: stores that own claim and lease expiry with their own (database) clock."""

    def claim_next(
        self, worker_id: str, ttl_s: float, owner_limit: int | None = None, yield_s: float = 0.0
    ) -> Lease | None: ...
    def renew_lease(self, run_id: str, epoch: int, ttl_s: float) -> Lease: ...
    def expired_runs(self) -> list[Run]: ...


class Worker(Protocol):
    """Worker protocol. Every call after claim carries the lease epoch."""

    def claim(self, worker_id: str) -> Lease | None: ...
    def heartbeat(self, run_id: str, epoch: int) -> Lease: ...
    def begin_step(
        self, run_id: str, epoch: int, name: str, idempotency_key: str, idempotent: bool
    ) -> Step: ...
    def complete_step(
        self,
        run_id: str,
        epoch: int,
        seq: int,
        result_ref: str,
        result_hash: str,
        tokens: int = 0,
        cost: float = 0.0,
    ) -> Step: ...
    def fail_step(self, run_id: str, epoch: int, seq: int, error_code: str) -> Step: ...
    def wait(
        self,
        run_id: str,
        epoch: int,
        kind: str,
        target: str,
        timeout_s: float | None = None,
        policy: str = "escalate",
    ) -> Wait: ...
    def finish(self, run_id: str, epoch: int, state: str, reason: str = "") -> Run: ...
    def get_wait(self, run_id: str) -> Wait | None: ...


class Engine(Worker, Protocol):
    def start_run(
        self,
        owner: str,
        actor: str,
        workflow_hash: str,
        budget: Budget | None = None,
        deadline_s: float | None = None,
        dedupe_key: str | None = None,
        parent_run_id: str | None = None,
        caller: str | None = None,
        correlation_id: str | None = None,
    ) -> Run: ...
    def get_run(self, run_id: str) -> Run: ...
    def list_runs(self, owner: str | None = None, state: str | None = None) -> list[Run]: ...
    def list_steps(self, run_id: str) -> list[Step]: ...
    def signal(
        self, run_id: str, name: str, signal_id: str, payload_ref: str | None = None
    ) -> None: ...
    def cancel(self, run_id: str) -> None: ...
    def tick(self) -> None:
        """Maintenance: timers, deadlines, cancel grace, lease expiry, approval poll, outbox
        relay."""
