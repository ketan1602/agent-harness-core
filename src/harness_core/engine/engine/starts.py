"""Run creation: dedupe, child derivation (depth, budget, deadline) and the insert."""

import uuid

from harness_core.engine.errors import DuplicateRun
from harness_core.engine.models import Budget, Run
from harness_core.engine.ports import Clock, Store
from harness_core.logger import get_logger

from .children import derive

log = get_logger(__name__)


class Starter:
    def __init__(self, store: Store, clock: Clock, max_depth: int) -> None:
        self._store, self._clock, self._max_depth = store, clock, max_depth

    def start(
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
        """Create a queued run, or return the existing one for the same (owner, dedupe_key)."""
        if dedupe_key and (found := self._store.find_by_dedupe(owner, dedupe_key)):
            return found
        now = self._clock.now()
        budget, deadline_at, depth = budget or Budget(), None, 0
        if deadline_s is not None:
            deadline_at = now + deadline_s
        if parent_run_id:
            depth, budget, deadline_at = derive(
                self._store, parent_run_id, budget, deadline_at, now, self._max_depth
            )
        run = Run(
            str(uuid.uuid4()),
            owner,
            actor,
            workflow_hash,
            budget=budget,
            depth=depth,
            deadline_at=deadline_at,
            dedupe_key=dedupe_key,
            parent_run_id=parent_run_id,
            caller=caller,
            correlation_id=correlation_id,
            created_at=now,
            updated_at=now,
        )
        return self._insert(run)

    def _insert(self, run: Run) -> Run:
        try:
            self._store.put_run(run)
        except DuplicateRun:  # a concurrent first delivery inserted the same (owner, dedupe_key)
            found = self._store.find_by_dedupe(run.owner, run.dedupe_key or "")
            if found is None:
                raise
            return found
        log.info(
            "run_started",
            trace_id=run.run_id,
            span_id=run.run_id,
            owner=run.owner,
            caller=run.caller,
            correlation_id=run.correlation_id,
        )
        return run
