from dataclasses import asdict, replace

from harness_core.engine.audit_events import cancel_event, run_state_event
from harness_core.engine.errors import DuplicateRun, StaleEpoch
from harness_core.engine.models import Run, Step, Wait
from harness_core.engine.states import TERMINAL

from .outbox import OutboxMixin
from .records import RecordsMixin


class InMemoryStore(RecordsMixin, OutboxMixin):
    """In-memory Store: for tests and local development. Not durable, one process only."""

    def __init__(self) -> None:
        super().__init__()
        self.runs: dict[str, Run] = {}
        self.steps: dict[tuple[str, int], Step] = {}
        self.waits: dict[str, Wait] = {}

    def put_run(self, run: Run, epoch: int | None = None, event: dict | None = None) -> None:
        if epoch is None:
            self._reject_duplicate(run)
            self._set_run(run)
        else:
            self._fence(run.run_id, epoch, "running")
            self._set_run(
                replace(
                    self.runs[run.run_id],
                    state=run.state,
                    reason=run.reason,
                    epoch=run.epoch,
                    updated_at=run.updated_at,
                )
            )
        if event is not None:
            self.outbox_add(event)

    def _reject_duplicate(self, run: Run) -> None:
        """The (owner, dedupe_key) unique constraint of the Postgres schema."""
        if (
            run.dedupe_key
            and (other := self.find_by_dedupe(run.owner, run.dedupe_key))
            and other.run_id != run.run_id
        ):
            raise DuplicateRun(f"{run.owner}/{run.dedupe_key}")

    def _set_run(self, new: Run) -> None:
        """Store the run and its audit events together (the Postgres trigger's twin)."""
        old = self.runs.get(new.run_id)
        self.runs[new.run_id] = new
        for event in (run_state_event(old, new), old and cancel_event(old, new)):
            if event:
                self.outbox_add(event)

    def _fence(self, run_id: str, epoch: int, state: str) -> None:
        cur = self.runs.get(run_id)
        if cur is None or cur.epoch != epoch or cur.state != state:
            raise StaleEpoch(f"{run_id}: epoch {epoch} / state {state} is not current")

    def get_run(self, run_id: str) -> Run | None:
        return self.runs.get(run_id)

    def list_runs(self, owner: str | None = None, state: str | None = None) -> list[Run]:
        return [
            r
            for r in self.runs.values()
            if (owner is None or r.owner == owner) and (state is None or r.state == state)
        ]

    def find_by_dedupe(self, owner: str, key: str) -> Run | None:
        return next(
            (r for r in self.runs.values() if r.owner == owner and r.dedupe_key == key), None
        )

    def put_step(self, step: Step, epoch: int | None = None) -> None:
        self.steps[(step.run_id, step.seq)] = step

    def put_step_and_run(self, step: Step, run: Run, epoch: int) -> None:
        self._fence(run.run_id, epoch, "running")
        self.put_step(step)
        self.put_run(run)

    def move_run(self, run: Run, epoch: int, from_state: str) -> None:
        self._fence(run.run_id, epoch, from_state)
        self._set_run(
            replace(
                self.runs[run.run_id], state=run.state, reason=run.reason, updated_at=run.updated_at
            )
        )

    def request_cancel(self, run_id: str, at: float) -> None:
        cur = self.runs[run_id]
        if cur.cancel_requested_at is None and cur.state not in TERMINAL:
            self._set_run(replace(cur, cancel_requested_at=at))

    def list_children(self, run_id: str) -> list[Run]:
        return [r for r in self.runs.values() if r.parent_run_id == run_id]

    def stoppable_runs(self, now: float) -> list[Run]:
        return [
            r
            for r in self.runs.values()
            if r.state not in TERMINAL
            and (
                r.cancel_requested_at is not None
                or (r.deadline_at is not None and r.deadline_at <= now)
                or (r.budget.max_wall_s is not None and r.created_at + r.budget.max_wall_s <= now)
            )
        ]

    def list_steps(self, run_id: str) -> list[Step]:
        return sorted(
            (s for (rid, _), s in self.steps.items() if rid == run_id), key=lambda s: s.seq
        )

    def put_wait(self, wait: Wait) -> None:
        self.waits[wait.run_id] = wait

    def put_wait_and_run(
        self,
        wait: Wait,
        run: Run,
        epoch: int,
        from_state: str,
        signal_id: str | None = None,
        event: dict | None = None,
    ) -> None:
        self._fence(run.run_id, epoch, from_state)
        self._set_run(
            replace(
                self.runs[run.run_id], state=run.state, reason=run.reason, updated_at=run.updated_at
            )
        )
        if event is not None:
            self.outbox_add(event)
        self.put_wait(wait)
        if signal_id is not None:
            key = (run.run_id, signal_id)
            self.signals[key] = replace(self.signals[key], delivered=True)

    def get_wait(self, run_id: str) -> Wait | None:
        return self.waits.get(run_id)

    def pending_waits(self) -> list[Wait]:
        return [w for w in self.waits.values() if w.state == "pending"]

    def dump(self) -> list[dict]:
        records = [
            *self.runs.values(),
            *self.steps.values(),
            *self.waits.values(),
            *self.signals.values(),
            *self.timers.values(),
            *self.leases.values(),
        ]
        return [asdict(r) for r in records] + list(self.outbox.values())
