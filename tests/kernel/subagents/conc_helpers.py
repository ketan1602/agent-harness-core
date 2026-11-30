"""Thread-safe test doubles for the concurrency tests. Every wait has a timeout so a deadlock
raises instead of hanging."""

import itertools
import threading

from harness_core.kernel.approvals import InMemoryApprovals
from harness_core.kernel.contracts import RiskTier, ToolResult
from harness_core.kernel.loop import Limits
from harness_core.kernel.policy import TierPolicy
from harness_core.kernel.subagents import BudgetLedger, ParentConfig
from harness_core.kernel.trace import InMemoryTelemetry
from tests.kernel.loop.helpers import FINAL, Registry

WAIT = 5.0
BIG = Limits(max_steps=1000, max_cost=1000.0, max_wall_seconds=1e9, max_tokens=10**9)


def roomy(**kw):
    """Parent limits that are large in every dimension except the ones overridden."""
    return Limits(**{**BIG.__dict__, **kw})


JOB = Limits(max_steps=20, max_cost=100.0, max_wall_seconds=1e6, max_tokens=10**6)


def reply(content="done", cost=0.0):
    usage = {"tokens_in": 1, "tokens_out": 1, "cost": cost}
    return {"content": content, "tool_calls": [], "usage": usage}


def call(name="echo", cost=1.0, **args):
    usage = {"tokens_in": 1, "tokens_out": 1, "cost": cost}
    return {"content": "", "tool_calls": [{"name": name, "arguments": args}], "usage": usage}


class SafeTool:
    def __init__(self, name="echo"):
        self.name, self.risk, self.idempotent = name, RiskTier.READ, True
        self.runs, self._lock = 0, threading.Lock()

    def run(self, arguments):
        with self._lock:
            self.runs += 1
        return ToolResult(call_id="x", status="ok", content="ok")


class KeyedProvider:
    """Stateless across children: the child is told apart by its system message (its
    instructions). Each key has its own script; the last reply repeats."""

    def __init__(self, scripts=None, default=FINAL):
        self.scripts, self.default = scripts or {}, default
        self.seen, self._lock, self._n = {}, threading.Lock(), {}

    def complete(self, messages, tools):
        key = messages[0]["content"]
        with self._lock:
            self.seen.setdefault(key, list(messages))
            i = self._n[key] = self._n.get(key, -1) + 1
        script = self.scripts.get(key)
        return self.default if script is None else script[min(i, len(script) - 1)]


class CountingProvider:
    """Infinite varying tool calls (so the stuck detector never fires); records overlap."""

    def __init__(self, cost=1.0, pause=0.0):
        self.cost, self.pause = cost, pause
        self._ids, self._lock = itertools.count(), threading.Lock()
        self.active = self.peak = self.calls = 0

    def complete(self, messages, tools):
        with self._lock:
            self.active += 1
            self.calls += 1
            self.peak = max(self.peak, self.active)
            i = next(self._ids)
        threading.Event().wait(self.pause)
        with self._lock:
            self.active -= 1
        return call("echo", self.cost, i=i)


class BarrierProvider:
    """Every child blocks in complete() until `parties` children are inside it together."""

    def __init__(self, parties):
        self._barrier = threading.Barrier(parties, timeout=WAIT)
        self.threads, self._lock = set(), threading.Lock()

    def complete(self, messages, tools):
        with self._lock:
            self.threads.add(threading.get_ident())
        self._barrier.wait()
        return reply(f"ok-{messages[0]['content']}")


class StepClock:
    """A thread-safe clock that advances by `step` on every read."""

    def __init__(self, step=1.0):
        self._t, self._step, self._lock = 0.0, step, threading.Lock()

    def __call__(self):
        with self._lock:
            self._t += self._step
            return self._t


class RecordingLedger(BudgetLedger):
    def __init__(self, parent):
        super().__init__(parent)
        self.granted = []

    def reserve(self, want=None):
        res = super().reserve(want)
        self.granted.append(res.limits)
        return res


def make_parent(provider, *tools, ask=(), allow=("echo", "other"), approvals=None, **kw):
    kw.setdefault("limits", BIG)
    return ParentConfig(
        provider,
        Registry(*(tools or (SafeTool(),))),
        InMemoryTelemetry(),
        TierPolicy(allow=allow, ask=ask),
        approvals or InMemoryApprovals(),
        run_id="p1",
        **kw,
    )


def run_bounded(fn, *args, timeout=30.0, **kw):
    """Run fn in a thread and fail (not hang) if it does not finish; re-raise its exception."""
    out = {}

    def target():
        try:
            out["value"] = fn(*args, **kw)
        except BaseException as exc:  # noqa: BLE001 - handed back to the calling thread below
            out["error"] = exc

    t = threading.Thread(target=target, daemon=True)
    t.start()
    t.join(timeout)
    assert not t.is_alive(), f"deadlock: {fn.__name__} did not finish in {timeout}s"
    if "error" in out:
        raise out["error"]
    return out["value"]


def run_threads(fns, timeout=WAIT * 2):
    """Start every fn together on its own thread, join all, return the results in order."""
    start, results = threading.Barrier(len(fns), timeout=WAIT), [None] * len(fns)

    def wrap(i, fn):
        start.wait()
        results[i] = fn()

    threads = [threading.Thread(target=wrap, args=(i, f), daemon=True) for i, f in enumerate(fns)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout)
    assert not any(t.is_alive() for t in threads), "deadlock: a thread did not finish"
    return results
