"""Tool-call journal: a completed call is never executed again.

Wraps the kernel's ToolExecutor. A call that ran is recorded under its call id (in the
application-side store, with its result). A replay of the same call after a crash returns the
recorded outcome and does not touch the tool. A non-idempotent tool leaves a `started` marker
before it runs: finding one without a result means the side effect may have happened, so the
bridge raises ToolInDoubt instead of running it twice. Policy, approval and hardline checks
all stay in the wrapped executor.
"""

from harness_core.kernel.contracts import ToolCall, ToolResult
from harness_core.kernel.loop.executor import Outcome
from harness_core.kernel.protocols import CheckpointStore, ToolRegistry

from .errors import ToolInDoubt
from .fence import Fence
from .storeutil import read_or_none, tool_key


def _recorded(rec: dict) -> Outcome:
    return Outcome(ToolResult(**rec["result"]), rec["decision"], rec["attempts"])


class JournalingExecutor:
    def __init__(
        self, inner, tools: ToolRegistry, store: CheckpointStore, run_id: str, fence: Fence
    ) -> None:
        self._inner, self._tools, self._store = inner, tools, store
        self._run_id, self._fence = run_id, fence

    def execute(self, call: ToolCall, approved: bool = False) -> Outcome:
        key = tool_key(self._run_id, call.id)
        rec = read_or_none(self._store, key)
        if rec is not None and rec["state"] == "done":
            return _recorded(rec)
        self._fence.check()
        tool = self._tools.get(call.name)
        guarded = tool is not None and not tool.idempotent
        if guarded:
            if rec is not None and rec["state"] == "started":
                raise ToolInDoubt(call.id)
            self._store.put(key, {"state": "started"})
        out = self._inner.execute(call, approved)
        self._record(key, out, guarded)
        return out

    def _record(self, key: str, out: Outcome, guarded: bool) -> None:
        if out.attempts > 0:  # the tool ran: keep its outcome
            body = {"result": out.result.model_dump(), "decision": out.decision}
            self._store.put(key, {"state": "done", "attempts": out.attempts, **body})
        elif guarded:  # denied or waiting for approval: nothing happened, clear the marker
            self._store.put(key, {"state": "idle"})
