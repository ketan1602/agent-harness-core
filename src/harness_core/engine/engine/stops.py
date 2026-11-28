"""Cancel, deadline and budget stops. All stops go through one epoch/state-conditional move.

Cancel is cooperative first (fence raises RunCancelled), then a hard stop after the grace
period. Queued and waiting runs have no worker, so they are stopped on the next tick.
"""

from dataclasses import replace

from harness_core.engine import states
from harness_core.engine.errors import StaleEpoch
from harness_core.engine.models import Run
from harness_core.engine.ports import Clock, Metrics, Store
from harness_core.logger import get_logger

from .runs import load

log = get_logger(__name__)
_CASCADE = {
    states.EXPIRED: states.EXPIRED,
    states.FAILED: states.CANCELLED,
    states.CANCELLED: states.CANCELLED,
}
_BUDGETS = (
    ("max_tokens", lambda r: r.usage.tokens),
    ("max_cost", lambda r: r.usage.cost),
    ("max_steps", lambda r: r.usage.steps),
)


class Stops:
    def __init__(self, store: Store, clock: Clock, grace_s: float, metrics: Metrics) -> None:
        self._store, self._clock, self._grace, self._metrics = store, clock, grace_s, metrics

    def _rules(self, run: Run, now: float) -> tuple[str, str] | None:
        """First matching rule: (terminal state, reason)."""
        requested = run.cancel_requested_at
        if requested is not None and (
            run.state != states.RUNNING or now >= requested + self._grace
        ):
            return states.CANCELLED, "cancel_requested"
        if run.deadline_at is not None and run.deadline_at <= now:
            return states.EXPIRED, "deadline"
        wall = run.budget.max_wall_s
        if wall is not None and run.created_at + wall <= now:
            return states.FAILED, "budget:max_wall_s"
        return None

    def cancel(self, run_id: str) -> None:
        """Flag the run and its non-terminal descendants. Idempotent; no-op on terminal runs."""
        run = load(self._store, run_id)
        if states.is_terminal(run.state):
            return
        now = self._clock.now()
        for target in [run, *self._descendants(run)]:
            self._store.request_cancel(target.run_id, now)
        log.info("cancel_requested", trace_id=run_id, span_id=run_id)

    def tick(self) -> None:
        now = self._clock.now()
        for run in self._store.stoppable_runs(now):
            if verdict := self._rules(run, now):
                self.stop(run.run_id, *verdict)

    def enforce_budget(self, run: Run, epoch: int) -> None:
        """After a step's usage is recorded: stop the run if a limit is exceeded."""
        for limit, used in _BUDGETS:
            cap = getattr(run.budget, limit)
            if cap is not None and used(run) > cap:
                self.stop(run.run_id, states.FAILED, f"budget:{limit}", epoch)
                return

    def stop(self, run_id: str, state: str, reason: str, epoch: int | None = None) -> None:
        run = load(self._store, run_id)
        if states.is_terminal(run.state):
            return
        try:
            self._store.move_run(
                replace(run, state=state, reason=reason, updated_at=self._clock.now()),
                run.epoch if epoch is None else epoch,
                run.state,
            )
        except StaleEpoch:  # a worker or another tick moved it first
            log.info("stop_skipped", trace_id=run_id, state=state)
            return
        self._metrics.incr("runs_stopped_total", state=state, reason=reason)
        log.warning("run_stopped", trace_id=run_id, span_id=run_id, state=state, reason=reason)
        for child in self._descendants(run):
            self.stop(child.run_id, _CASCADE[state], f"parent_{state}")

    def _descendants(self, run: Run) -> list[Run]:
        found = [
            c for c in self._store.list_children(run.run_id) if not states.is_terminal(c.state)
        ]
        return found + [d for c in found for d in self._descendants(c)]
