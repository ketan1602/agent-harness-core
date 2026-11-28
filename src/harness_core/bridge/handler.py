"""The engine activity that runs the kernel loop for a claimed run.

Segments: a claimed run runs (or resumes) the loop until it ends or needs a human. At an
approval stop the checkpoint is already saved; the activity opens an engine approval wait on
the kernel request id and returns, which frees the lease. The engine re-queues the run when the
wait is decided or expires, and the next claim resumes from the checkpoint.

The activity never catches StaleEpoch (a stale worker must stop) and lets RunCancelled reach
the worker, which finishes the run as cancelled. The worker's own settle step then reports
"lease_lost" for a run the activity parked or finished itself; the run state is correct.
"""

from harness_core.engine import states
from harness_core.engine.errors import RunCancelled, StaleEpoch
from harness_core.engine.ports import Engine
from harness_core.engine.worker import ActivityRegistry, ActivityResult, StepContext
from harness_core.kernel.loop import result as r
from harness_core.logger import get_logger

from .config import BridgeConfig
from .errors import EngineStopped, ToolInDoubt
from .metrics import BridgeMetrics
from .outcomes import APPROVAL_ROUNDS_EXCEEDED, outcome_for, summary_ref
from .payloads import RunPayloads
from .segment import Segment

log = get_logger(__name__)


class BridgeActivity:
    def __init__(self, engine: Engine, payloads: RunPayloads, config: BridgeConfig) -> None:
        self._engine, self._payloads, self._cfg = engine, payloads, config
        self._m = BridgeMetrics(config.metrics)
        self._expected = {
            RunCancelled: self._cancelled,
            StaleEpoch: self._stale,
            EngineStopped: self._engine_stopped,
            ToolInDoubt: self._in_doubt,
        }

    def __call__(self, ctx: StepContext) -> ActivityResult:
        self._m.segment_started()
        log.info("segment_started", trace_id=ctx.run_id, span_id=self._span(ctx), epoch=ctx.epoch)
        try:
            return self._run(ctx)
        except (RunCancelled, StaleEpoch, EngineStopped, ToolInDoubt) as exc:
            return self._expected[type(exc)](ctx, exc)
        except Exception as exc:
            self._m.segment_failed(type(exc).__name__)
            log.error(
                "segment_failed",
                trace_id=ctx.run_id,
                span_id=self._span(ctx),
                error_type=type(exc).__name__,
            )
            raise

    def _run(self, ctx: StepContext) -> ActivityResult:
        run = self._engine.get_run(ctx.run_id)
        seg = Segment(self._engine, self._payloads, self._cfg, ctx, run, self._m)
        res = seg.start()
        while res.status == r.AWAITING_APPROVAL and res.pending is not None:
            if len(res.approvals) > self._cfg.max_approval_rounds:
                return self._rounds_exceeded(ctx, seg, res)
            parked = self._park(ctx, res)
            if parked is not None:
                return parked
            before = res.pending.request_id
            res = seg.resume(res)
            if res.pending is not None and res.pending.request_id == before:
                raise RuntimeError("approval still pending after the engine decided")
        return self._finish(ctx, res)

    def _park(self, ctx: StepContext, res: r.RunResult) -> ActivityResult | None:
        """Open the engine wait. None when it was decided at once and the loop can go on."""
        request_id = res.pending.request_id
        self._engine.wait(
            ctx.run_id,
            ctx.epoch,
            "approval",
            request_id,
            timeout_s=self._cfg.approval_timeout_s,
            policy="continue_with_default",  # expiry resumes the kernel, which records it
        )
        state = self._engine.get_run(ctx.run_id).state
        if state == states.RUNNING:
            return None
        if state == states.WAITING:
            self._m.approval_waited()
            log.info("approval_wait", trace_id=ctx.run_id, span_id=request_id, epoch=ctx.epoch)
            return ActivityResult(f"awaiting:{request_id}")
        return self._engine_stopped(ctx, EngineStopped(state, ""))

    def _rounds_exceeded(self, ctx: StepContext, seg: Segment, res: r.RunResult) -> ActivityResult:
        """The call is recorded as never executed and can no longer be granted."""
        seg.refuse(res.pending.request_id)
        res.status, res.stop_reason = r.STOPPED, APPROVAL_ROUNDS_EXCEEDED
        self._m.approval_rounds_exceeded()
        log.warning(
            "approval_rounds_exceeded",
            trace_id=ctx.run_id,
            span_id=res.pending.request_id,
            rounds=len(res.approvals),
            max_rounds=self._cfg.max_approval_rounds,
        )
        return self._finish(ctx, res)

    def _finish(self, ctx: StepContext, res: r.RunResult) -> ActivityResult:
        out = outcome_for(res)
        if out.state != states.SUCCEEDED:  # the worker finishes a success itself
            self._engine.finish(ctx.run_id, ctx.epoch, out.state, out.reason)
        self._m.segment_completed(out.state)
        log.info(
            "segment_completed",
            trace_id=ctx.run_id,
            span_id=self._span(ctx),
            state=out.state,
            reason=out.reason,
            steps=res.steps,
        )
        return ActivityResult(summary_ref(res))

    def _cancelled(self, ctx: StepContext, exc: Exception) -> ActivityResult:
        self._m.segment_completed("cancelled")
        log.warning("segment_cancelled", trace_id=ctx.run_id, span_id=self._span(ctx))
        raise exc

    def _stale(self, ctx: StepContext, exc: Exception) -> ActivityResult:
        self._m.segment_failed("StaleEpoch")
        log.warning("segment_stale", trace_id=ctx.run_id, span_id=self._span(ctx), epoch=ctx.epoch)
        raise exc

    def _engine_stopped(self, ctx: StepContext, exc: EngineStopped) -> ActivityResult:
        self._m.segment_completed(exc.state)
        log.warning(
            "segment_engine_stopped", trace_id=ctx.run_id, state=exc.state, reason=exc.reason
        )
        return ActivityResult(f"engine:{exc.state}:{exc.reason}")

    def _in_doubt(self, ctx: StepContext, exc: ToolInDoubt) -> ActivityResult:
        self._engine.finish(ctx.run_id, ctx.epoch, states.FAILED, "needs_human")
        self._m.segment_completed("needs_human")
        log.error("tool_in_doubt", trace_id=ctx.run_id, span_id=self._span(ctx))
        return ActivityResult("tool_in_doubt")

    @staticmethod
    def _span(ctx: StepContext) -> str:
        return f"{ctx.run_id}:bridge:{ctx.attempt}"


def register_agent_activity(
    registry: ActivityRegistry, name: str, activity: BridgeActivity
) -> BridgeActivity:
    """Register under `name`: a run whose workflow_hash is `name` is served by the bridge.
    Idempotent as far as the engine is concerned: a lost lease resumes from the checkpoint,
    and the bridge itself stops a non-idempotent tool call it cannot account for."""
    registry.register(name, idempotent=True)(activity)
    return activity
