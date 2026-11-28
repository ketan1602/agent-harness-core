"""Doubles and the environment shared by the bridge tests: an engine over a store, a worker
factory, scripted providers and tools. Scripted providers exercise logic only."""

from dataclasses import dataclass

from harness_core.bridge import (
    BridgeActivity,
    BridgeConfig,
    Capabilities,
    InMemoryPayloads,
    register_agent_activity,
)
from harness_core.engine.engine import Engine
from harness_core.engine.testkit import FakeApprovals, FakeAudit, InMemoryMetrics
from harness_core.engine.worker import ActivityRegistry, Worker
from harness_core.kernel.contracts import RiskTier, ToolResult
from harness_core.kernel.loop import AllowRulesPolicy
from harness_core.kernel.trace import InMemoryTelemetry

WORKFLOW = "agent_run"
LEASE_TTL_S = 30
OWNER, ACTOR, APPROVER = "owner-1", "agent-1", "approver-1"


class ByStepProvider:
    """Replay-safe script: the reply depends only on how many assistant turns the history has."""

    def __init__(self, *replies):
        self.replies, self.calls = list(replies), 0

    def complete(self, messages, tools):
        self.calls += 1
        turn = sum(1 for m in messages if m["role"] == "assistant")
        return self.replies[min(turn, len(self.replies) - 1)]


def reply(name, args=None, tokens=(5, 2), cost=0.0):
    usage = {"tokens_in": tokens[0], "tokens_out": tokens[1], "cost": cost}
    return {"content": "", "tool_calls": [{"name": name, "arguments": args or {}}], "usage": usage}


FINAL = {"content": "done", "tool_calls": [], "usage": {"tokens_in": 1, "tokens_out": 1}}


class CountingTool:
    def __init__(self, name, risk=RiskTier.READ, idempotent=True, on_run=None):
        self.name, self.risk, self.idempotent = name, risk, idempotent
        self.runs, self._on_run = 0, on_run

    def run(self, arguments):
        self.runs += 1
        if self._on_run:
            self._on_run()
        return ToolResult(call_id="x", status="ok", content=f"{self.name} ok")


class Tools:
    def __init__(self, *tools):
        self._t = {t.name: t for t in tools}

    def get(self, name):
        return self._t.get(name)

    def names(self):
        return list(self._t)

    def specs(self):
        return [{"name": n} for n in self._t]


@dataclass
class Env:
    engine: Engine
    store: object
    clock: object
    approvals: FakeApprovals
    audit: FakeAudit
    metrics: InMemoryMetrics
    payloads: InMemoryPayloads
    activity: BridgeActivity
    registry: ActivityRegistry
    telemetry: InMemoryTelemetry

    def start(self, task="settle invoice 4711", budget=None, actor=ACTOR):
        run = self.engine.start_run(OWNER, actor, WORKFLOW, budget)
        self.payloads.put_task(run.run_id, task)
        return run

    def worker(self, worker_id="w1"):
        return Worker(self.engine, self.registry, worker_id, LEASE_TTL_S, metrics=self.metrics)

    def run(self, run_id):
        return self.engine.get_run(run_id)

    def decide(self, run_id, decision, approver=APPROVER):
        """What an approver does through the engine's Approvals port, then the engine tick."""
        request_id = self.engine.get_wait(run_id).request_id
        self.approvals.resolve(request_id, decision, approver)
        self.engine.tick()


def make_env(
    store, clock, provider, tools, policy=None, timeout_s=None, payloads=None, max_rounds=3
):
    """`provider` is a factory: every capabilities() call gets a fresh, replayable script."""
    approvals, audit, metrics = FakeApprovals(), FakeAudit(), InMemoryMetrics()
    engine = Engine(store, clock, LEASE_TTL_S, approvals=approvals, audit=audit, metrics=metrics)
    policy = policy or AllowRulesPolicy(allow=list(tools.names()), ask=[])
    payloads = payloads or InMemoryPayloads(lambda run_id: Capabilities(provider(), tools, policy))
    telemetry = InMemoryTelemetry()
    activity = BridgeActivity(
        engine,
        payloads,
        BridgeConfig(telemetry, timeout_s, metrics=metrics, max_approval_rounds=max_rounds),
    )
    registry = ActivityRegistry()
    register_agent_activity(registry, WORKFLOW, activity)
    return Env(
        engine, store, clock, approvals, audit, metrics, payloads, activity, registry, telemetry
    )


class Providers:
    """A provider factory that remembers what it built, so tests can count model calls."""

    def __init__(self, *replies, hook=None):
        self.replies, self.built, self._hook = replies, [], hook

    def __call__(self):
        provider = ByStepProvider(*self.replies)
        if self._hook:
            inner = provider.complete
            provider.complete = lambda messages, tools: (
                self._hook(provider) or inner(messages, tools)
            )
        self.built.append(provider)
        return provider

    @property
    def calls(self):
        return sum(p.calls for p in self.built)
