"""The fence: every bridge write and every tool start passes it first.

It renews the lease and raises StaleEpoch (the lease moved to a newer worker) or RunCancelled
(a cancel was requested). Nothing here catches either: a stale worker must stop, not recover.
"""

from harness_core.engine.errors import RunCancelled
from harness_core.engine.ports import Engine
from harness_core.engine.worker import StepContext


class Fence:
    def __init__(self, engine: Engine, ctx: StepContext) -> None:
        self._engine, self._ctx = engine, ctx

    def check(self) -> None:
        if self._ctx.cancelled.is_set():  # the worker's heartbeat already saw the cancel
            raise RunCancelled(self._ctx.run_id)
        self._engine.heartbeat(self._ctx.run_id, self._ctx.epoch)
