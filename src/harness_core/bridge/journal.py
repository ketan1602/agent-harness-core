"""Checkpoint store wrapper: fences every write and journals each kernel step in the engine.

Each state checkpoint is one engine step `step:<n>`: its result_ref is the checkpoint key, its
hash covers the state record, and the token and cost deltas since the last journalled step are
the usage reported to the engine. The engine therefore sees only ids, hashes and counts, and
a stale worker is stopped before it writes anything. Replaying a journalled step is a no-op,
so usage is never counted twice.
"""

import json
from typing import Any

from harness_core.engine import states
from harness_core.engine.ports import Engine
from harness_core.engine.worker import StepContext
from harness_core.kernel.protocols import CheckpointStore

from .errors import EngineStopped
from .fence import Fence
from .storeutil import digest


def _is_state(key: str) -> bool:
    return "/state/" in key


class JournalingCheckpoints:
    def __init__(
        self, inner: CheckpointStore, engine: Engine, fence: Fence, ctx: StepContext
    ) -> None:
        self._inner, self._engine, self._fence, self._ctx = inner, engine, fence, ctx

    def put(self, key: str, payload: dict[str, Any]) -> None:
        self._fence.check()
        if not _is_state(key):
            self._inner.put(key, payload)
            return
        ctx, name = self._ctx, f"step:{payload['steps']}"
        step = self._engine.begin_step(ctx.run_id, ctx.epoch, name, f"{ctx.run_id}:{name}", True)
        self._inner.put(key, payload)  # fenced above; the step stays 'started' if we die here
        if step.state != "completed":
            self._complete(step.seq, key, payload)

    def get(self, key: str) -> dict[str, Any]:
        return self._inner.get(key)

    def latest(self, run_id: str) -> str | None:
        return self._inner.latest(run_id)

    def _complete(self, seq: int, key: str, payload: dict[str, Any]) -> None:
        ctx = self._ctx
        used = self._engine.get_run(ctx.run_id).usage
        tokens = payload["tokens_in"] + payload["tokens_out"] - used.tokens
        cost = payload["cost"] - used.cost
        record_hash = digest(json.dumps(payload, sort_keys=True, default=str), 64)
        self._engine.complete_step(
            ctx.run_id, ctx.epoch, seq, key, record_hash, max(0, tokens), max(0.0, cost)
        )
        after = self._engine.get_run(ctx.run_id)  # the engine enforces the budget on complete
        if states.is_terminal(after.state):
            raise EngineStopped(after.state, after.reason)
