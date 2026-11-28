"""Run one claimed lease: one durable step per activity, heartbeats while it runs."""

import hashlib
import threading
from dataclasses import dataclass

from harness_core.engine.errors import RunCancelled, StaleEpoch
from harness_core.engine.ports import Engine, Metrics
from harness_core.logger import get_logger

from .context import ActivityResult, StepContext
from .registry import Activity, ActivityRegistry

log = get_logger(__name__)


@dataclass
class _Box:
    result: ActivityResult | None = None
    error: BaseException | None = None


def _normalise(out) -> ActivityResult:
    if isinstance(out, ActivityResult):
        return out
    return ActivityResult(out or "")


def _call(activity: Activity, ctx: StepContext, box: _Box) -> None:
    try:
        box.result = _normalise(activity.fn(ctx))
    except BaseException as exc:  # noqa: BLE001 - handed to the runner thread, which logs it
        box.error = exc


class Runner:
    def __init__(
        self, engine: Engine, registry: ActivityRegistry, metrics: Metrics, heartbeat_s: float
    ) -> None:
        self._e, self._reg, self._m, self._hb = engine, registry, metrics, heartbeat_s

    def run(self, lease) -> str:
        """Process the lease; returns the outcome label. Never raises for run-level failures."""
        rid, epoch = lease.run_id, lease.epoch
        try:
            return self._run(lease)
        except StaleEpoch:
            log.warning("lease_lost", trace_id=rid, span_id=rid, epoch=epoch)
            self._m.incr("worker_lease_lost_total")
            return "lease_lost"
        except RunCancelled:
            self._e.finish(rid, epoch, "cancelled", "cancel_requested")
            return "cancelled"

    def _run(self, lease) -> str:
        run = self._e.get_run(lease.run_id)
        activity = self._reg.get(run.workflow_hash)
        if activity is None:
            self._e.finish(run.run_id, lease.epoch, "failed", "unknown_activity")
            return "unknown_activity"
        key = f"{run.run_id}:{activity.name}"
        step = self._e.begin_step(run.run_id, lease.epoch, activity.name, key, activity.idempotent)
        if step.state == "completed":  # resumed after the step finished: never re-execute
            self._e.finish(run.run_id, lease.epoch, "succeeded")
            return "succeeded"
        self._m.incr("worker_steps_started_total", activity=activity.name)
        ctx = StepContext(run.run_id, run.owner, run.actor, lease.epoch, step.attempt, key)
        box = self._execute(activity, ctx)
        return self._settle(lease, step.seq, activity, box)

    def _execute(self, activity: Activity, ctx: StepContext) -> _Box:
        box, span = _Box(), f"{ctx.run_id}:{activity.name}"
        thread = threading.Thread(target=_call, args=(activity, ctx, box), daemon=True)
        log.info("activity_started", trace_id=ctx.run_id, span_id=span, activity=activity.name)
        thread.start()
        while thread.is_alive():
            thread.join(self._hb)
            if thread.is_alive():
                self._beat(ctx)
        return box

    def _beat(self, ctx: StepContext) -> None:
        try:
            self._e.heartbeat(ctx.run_id, ctx.epoch)
        except (StaleEpoch, RunCancelled):
            ctx.cancelled.set()  # cooperative flag; the activity thread is abandoned, not killed
            raise

    def _settle(self, lease, seq: int, activity: Activity, box: _Box) -> str:
        rid, epoch = lease.run_id, lease.epoch
        if box.error is not None:
            code = type(box.error).__name__
            log.error(
                "activity_failed",
                trace_id=rid,
                span_id=f"{rid}:{activity.name}",
                activity=activity.name,
                error_code=code,
            )
            self._e.fail_step(rid, epoch, seq, code)
            self._m.incr("worker_steps_failed_total", activity=activity.name)
            self._e.finish(rid, epoch, "failed", code)
            return "failed"
        res = box.result
        digest = hashlib.sha256(res.result_ref.encode()).hexdigest()
        self._e.complete_step(rid, epoch, seq, res.result_ref, digest, res.tokens, res.cost)
        self._m.incr("worker_steps_completed_total", activity=activity.name)
        self._e.finish(rid, epoch, "succeeded")
        return "succeeded"
