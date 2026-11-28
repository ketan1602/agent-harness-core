"""One segment of a run: build the loop for a claimed lease, then start or resume it."""

from harness_core.engine.models import Run
from harness_core.engine.ports import Engine
from harness_core.engine.worker import StepContext
from harness_core.kernel.loop import result as r
from harness_core.kernel.loop.checkpoint import restore

from .approvals import EngineApprovals
from .config import BridgeConfig
from .fence import Fence
from .journal import JournalingCheckpoints
from .limits import limits_from_budget
from .loop import DurableLoop
from .metrics import BridgeMetrics
from .payloads import RunPayloads


class Segment:
    def __init__(
        self,
        engine: Engine,
        payloads: RunPayloads,
        config: BridgeConfig,
        ctx: StepContext,
        run: Run,
        metrics: BridgeMetrics,
    ) -> None:
        self._fence = fence = Fence(engine, ctx)
        self._store = JournalingCheckpoints(payloads.checkpoints(run.run_id), engine, fence, ctx)
        self._approvals = EngineApprovals(engine, self._store, run.run_id)
        caps = payloads.capabilities(run.run_id)
        self._loop = DurableLoop(
            caps.provider,
            caps.tools,
            caps.policy,
            config.telemetry,
            limits_from_budget(run.budget, config.base_limits),
            approvals=self._approvals,
            checkpoints=self._store,
            fence=fence,
        )
        self._payloads, self._run, self._m = payloads, run, metrics

    def start(self) -> r.RunResult:
        """A new run, or a continuation from the last checkpoint (after approval or a crash)."""
        self._fence.check()  # a stale or cancelled worker must not spend a model call
        run_id = self._run.run_id
        ref = self._store.latest(run_id)
        if ref is None:
            task = self._payloads.task(run_id)
            return self._loop.run(task, run_id=run_id, actor=self._run.actor)
        self._count_resume(restore(self._store, ref))
        return self._loop.resume_from(ref)

    def refuse(self, request_id: str) -> None:
        self._approvals.refuse(request_id)

    def resume(self, res: r.RunResult) -> r.RunResult:
        return self._loop.resume(res)

    def _count_resume(self, saved: r.RunResult) -> None:
        if saved.pending is None:
            self._m.crash_resumed()
        else:
            self._m.approval_resumed(self._approvals.status(saved.pending.request_id).status)
