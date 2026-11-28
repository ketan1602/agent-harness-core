"""The kernel loop with its tool executor wrapped by the tool-call journal and its stuck
detector seeded from the history.

Subclasses AgentLoop only to wrap the per-run executor that `_bind` builds, so every execution
path (run, resume_from, resume) is journalled. The loop itself, its policy and its limits are
the kernel's, unchanged.
"""

from harness_core.kernel.contracts import ToolCall
from harness_core.kernel.loop import AgentLoop
from harness_core.kernel.loop import result as r

from .fence import Fence
from .tool_journal import JournalingExecutor


class DurableLoop(AgentLoop):
    def __init__(self, *args, fence: Fence, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self._fence = fence

    def _bind(self, res: r.RunResult) -> None:
        super()._bind(res)
        self._seed_stuck(res)
        self._exec = JournalingExecutor(
            self._exec, self._tools, self._checkpoints, res.run_id, self._fence
        )

    def _seed_stuck(self, res: r.RunResult) -> None:
        """The stuck detector is rebuilt on every bind (each segment and resume); replaying the
        calls already in the history makes repeats count across a park or a crash."""
        for message in res.messages:
            for raw in message.get("tool_calls") or ():
                self._stuck_now.observe(ToolCall(**raw))
