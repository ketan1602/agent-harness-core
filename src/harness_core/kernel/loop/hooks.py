"""Per-run hooks: compaction before a model call, checkpoint after a step. Traces carry counts and ids only."""

from __future__ import annotations

from harness_core.kernel.context import Compactor
from harness_core.kernel.loop import checkpoint
from harness_core.kernel.loop import result as r
from harness_core.kernel.loop.limits import Limits
from harness_core.kernel.loop.tracer import Tracer
from harness_core.kernel.protocols import CheckpointStore


class RunHooks:
    def __init__(
        self,
        tracer: Tracer,
        limits: Limits,
        compactor: Compactor | None,
        store: CheckpointStore | None,
    ) -> None:
        self._tracer, self._limits, self._compactor, self._store = tracer, limits, compactor, store

    def before_model(self, res: r.RunResult) -> None:
        if self._compactor is None or not self._compactor.needed(res.messages):
            self._bill(res)  # history summaries from tool calls are billed even without compaction
            return
        s = self._compactor.compact(res.messages, res.protected_call_ids)
        self._bill(res)
        self._tracer.emit(
            "compaction",
            before_tokens=s.before_tokens,
            after_tokens=s.after_tokens,
            stubbed=s.stubbed,
            protected=s.protected,
            message_count=s.messages,
        )
        self._tracer.count("agent_compactions")

    def _bill(self, res: r.RunResult) -> None:
        if self._compactor is None:
            return
        used = self._compactor.take_usage()
        res.tokens_in += int(used["tokens_in"])
        res.tokens_out += int(used["tokens_out"])
        res.cost += used["cost"]

    def checkpoint(self, res: r.RunResult) -> None:
        if self._store is None:
            return
        res.trace_seq = self._tracer.seq + 1  # the checkpoint event below consumes one seq
        ref = checkpoint.save(self._store, res, self._limits)
        self._tracer.emit(
            "checkpoint_saved", ref=ref, steps=res.steps, message_count=len(res.messages)
        )
