"""Step journal: begin, complete, fail. Stores refs and hashes only."""

from collections.abc import Callable
from dataclasses import replace

from harness_core.engine.models import Run, Step, Usage
from harness_core.engine.ports import Clock, Store
from harness_core.engine.testkit.crash import CrashInjector
from harness_core.logger import get_logger

from .runs import fence

log = get_logger(__name__)


class Journal:
    def __init__(
        self,
        store: Store,
        clock: Clock,
        crash: CrashInjector,
        after_usage: Callable[[Run, int], None] = lambda run, epoch: None,
    ) -> None:
        self._store, self._clock, self._crash = store, clock, crash
        self._after_usage = after_usage

    def begin(self, run_id: str, epoch: int, name: str, key: str, idempotent: bool) -> Step:
        fence(self._store, run_id, epoch)
        steps = self._store.list_steps(run_id)
        existing = next((s for s in steps if s.name == name), None)
        if existing and existing.state == "completed":
            return existing
        self._crash.at("begin_step.before_write")
        if existing:
            step = replace(
                existing,
                state="started",
                attempt=existing.attempt + 1,
                error_code="",
                started_at=self._clock.now(),
                finished_at=None,
            )
        else:
            step = Step(run_id, len(steps) + 1, name, key, idempotent, started_at=self._clock.now())
        self._store.put_step(step, epoch)
        self._crash.at("begin_step.after_journal")
        log.info(
            "step_started",
            trace_id=run_id,
            span_id=f"{run_id}:{step.seq}",
            step=name,
            attempt=step.attempt,
        )
        return step

    def _get(self, run_id: str, seq: int) -> Step:
        return next(s for s in self._store.list_steps(run_id) if s.seq == seq)

    def complete(
        self,
        run_id: str,
        epoch: int,
        seq: int,
        result_ref: str,
        result_hash: str,
        tokens: int = 0,
        cost: float = 0.0,
    ) -> Step:
        run = fence(self._store, run_id, epoch)
        step = self._get(run_id, seq)
        self._crash.at("complete_step.before_write")
        done = replace(
            step,
            state="completed",
            result_ref=result_ref,
            result_hash=result_hash,
            finished_at=self._clock.now(),
        )
        usage = Usage(run.usage.steps + 1, run.usage.tokens + tokens, run.usage.cost + cost)
        updated = replace(run, usage=usage, updated_at=self._clock.now())
        self._store.put_step_and_run(done, updated, epoch)
        self._crash.at("complete_step.after_write")
        self._after_usage(updated, epoch)
        log.info("step_completed", trace_id=run_id, span_id=f"{run_id}:{seq}", step=step.name)
        return done

    def fail(self, run_id: str, epoch: int, seq: int, error_code: str) -> Step:
        fence(self._store, run_id, epoch)
        failed = replace(
            self._get(run_id, seq),
            state="failed",
            error_code=error_code,
            finished_at=self._clock.now(),
        )
        self._store.put_step(failed, epoch)
        log.warning(
            "step_failed", trace_id=run_id, span_id=f"{run_id}:{seq}", error_code=error_code
        )
        return failed
