"""Engine facade: the worker protocol and maintenance tick over single-purpose collaborators."""

from dataclasses import replace

from harness_core.engine import states
from harness_core.engine.errors import StaleEpoch
from harness_core.engine.models import Budget, Lease, Run, Step, Wait
from harness_core.engine.ports import Approvals, Audit, Clock, Metrics, Store
from harness_core.engine.redaction import redact
from harness_core.engine.testkit.crash import CrashInjector
from harness_core.engine.testkit.metrics import NullMetrics
from harness_core.logger import get_logger

from .journal import Journal
from .leases import Leases
from .outbox import Relay
from .runs import fence, load, transition
from .starts import Starter
from .stops import Stops
from .waits import Waits

log = get_logger(__name__)


class RunEngine:
    def __init__(
        self,
        store: Store,
        clock: Clock,
        lease_ttl_s: float,
        crash: CrashInjector | None = None,
        approvals: Approvals | None = None,
        audit: Audit | None = None,
        metrics: Metrics | None = None,
        cancel_grace_s: float = 10.0,
        owner_limit: int | None = None,
        resume_yield_s: float = 5.0,
        max_depth: int = 3,
        **_,
    ) -> None:
        self._store, self._clock = store, clock
        self._starter = Starter(store, clock, max_depth)
        metrics = metrics or NullMetrics()
        self._leases = Leases(store, clock, lease_ttl_s, owner_limit, resume_yield_s)
        crash = crash or CrashInjector()
        self._stops = Stops(store, clock, cancel_grace_s, metrics)
        self._journal = Journal(store, clock, crash, self._stops.enforce_budget)
        self._waits = Waits(store, clock, approvals, crash, metrics)
        self._relay = Relay(store, clock, audit, metrics, crash)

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
    ) -> Run:
        return self._starter.start(
            owner,
            actor,
            workflow_hash,
            budget,
            deadline_s,
            dedupe_key,
            parent_run_id,
            caller,
            correlation_id,
        )

    def get_run(self, run_id: str) -> Run:
        return load(self._store, run_id)

    def list_runs(self, owner: str | None = None, state: str | None = None) -> list[Run]:
        return self._store.list_runs(owner, state)

    def list_steps(self, run_id: str) -> list[Step]:
        load(self._store, run_id)  # LookupError for an unknown run
        return self._store.list_steps(run_id)

    def claim(self, worker_id: str) -> Lease | None:
        return self._leases.claim(worker_id)

    def heartbeat(self, run_id: str, epoch: int) -> Lease:
        return self._leases.heartbeat(run_id, epoch)

    def begin_step(
        self, run_id: str, epoch: int, name: str, idempotency_key: str, idempotent: bool
    ) -> Step:
        return self._journal.begin(run_id, epoch, name, idempotency_key, idempotent)

    def complete_step(
        self,
        run_id: str,
        epoch: int,
        seq: int,
        result_ref: str,
        result_hash: str,
        tokens: int = 0,
        cost: float = 0.0,
    ) -> Step:
        return self._journal.complete(run_id, epoch, seq, result_ref, result_hash, tokens, cost)

    def fail_step(self, run_id: str, epoch: int, seq: int, error_code: str) -> Step:
        return self._journal.fail(run_id, epoch, seq, redact(error_code))

    def finish(self, run_id: str, epoch: int, state: str, reason: str = "") -> Run:
        run = load(self._store, run_id)
        if states.is_terminal(run.state):
            states.validate_transition(run.state, state)  # raises InvalidTransition
        run = fence(self._store, run_id, epoch, allow_cancelled=True)
        return transition(self._store, self._clock, run, state, redact(reason), fence_epoch=epoch)

    def wait(
        self,
        run_id: str,
        epoch: int,
        kind: str,
        target: str,
        timeout_s: float | None = None,
        policy: str = "escalate",
    ) -> Wait:
        return self._waits.open(run_id, epoch, kind, target, timeout_s, policy)

    def get_wait(self, run_id: str) -> Wait | None:
        return self._store.get_wait(run_id)

    def signal(
        self, run_id: str, name: str, signal_id: str, payload_ref: str | None = None
    ) -> None:
        self._waits.signal(run_id, redact(name), signal_id, redact(payload_ref))

    def cancel(self, run_id: str) -> None:
        self._stops.cancel(run_id)

    def tick(self) -> None:
        for run in self._leases.expired_runs():
            try:
                self._reclaim(run)
            except StaleEpoch:  # another tick or a finishing worker got there first
                log.info("reclaim_skipped", trace_id=run.run_id)
        self._stops.tick()
        self._waits.tick()
        self._relay.tick()

    def _reclaim(self, run: Run) -> None:
        """Resume rule for a lost lease: a started non-idempotent step needs a human."""
        epoch = run.epoch  # the write is conditional on this epoch, and bumps it
        run = replace(run, epoch=epoch + 1)  # fences the old worker immediately
        stuck = [
            s
            for s in self._store.list_steps(run.run_id)
            if s.state == "started" and not s.idempotent
        ]
        log.warning("lease_expired", trace_id=run.run_id, epoch=run.epoch)
        if stuck:
            transition(
                self._store, self._clock, run, states.FAILED, "needs_human", fence_epoch=epoch
            )
        else:
            transition(self._store, self._clock, run, states.QUEUED, fence_epoch=epoch)
