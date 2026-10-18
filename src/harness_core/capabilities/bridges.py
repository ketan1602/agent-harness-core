"""Bridges: the existing harness_core classes, seen through the capability contracts.

Each bridge passes harness_core behaviour through faithfully. Where harness_core offers nothing
for a contract method the bridge raises NotImplementedError, so the conformance kit reports the
gap instead of the bridge quietly filling it.
"""
from __future__ import annotations

from collections.abc import Callable
from uuid import uuid4

from harness_core.audit import AuditEmitter
from harness_core.authority import AuthorityViolationError, DecisionAuthority, authority_guard
from harness_core.retry import RetryPolicy, with_retry
from harness_core.schemas import HarnessConfig
from harness_core.sensors import SensorRunner
from harness_core.tools import ToolRegistry


class RetryExecution:
    """Execution on RetryPolicy and with_retry."""

    def __init__(self, handler: Callable, config: HarnessConfig | None = None) -> None:
        self._handler = handler
        self._policy = RetryPolicy(config or HarnessConfig(retry_base_delay_seconds=0.0))

    async def execute(self, request: dict) -> dict:
        output, attempts = await with_retry(self._handler, self._policy, "run", "execute", request)
        return {"output": output, "attempts": attempts}


class RegistryTools:
    """Tools on ToolRegistry, one registry per identity."""

    def __init__(self, grants: dict[str, set[str]]) -> None:
        self._grants = grants
        self._fns: dict[str, Callable] = {}
        self._registries: dict[str, ToolRegistry] = {}

    def register(self, name: str, fn: Callable, required: tuple[str, ...] = ()) -> None:
        self._fns[name] = fn

    def _registry(self, identity: str) -> ToolRegistry:
        if identity not in self._registries:
            registry = ToolRegistry(allowed_tools=sorted(self._grants.get(identity, set())))
            for name, fn in self._fns.items():
                registry.register(name)(fn)
            self._registries[identity] = registry
        return self._registries[identity]

    async def check(self, tool: str, arguments: dict, identity: str) -> dict:
        return self._registry(identity).check(
            tool, DecisionAuthority.DECIDE_WITHIN_SCOPE, **arguments)

    async def invoke(self, tool: str, arguments: dict, identity: str):
        return await self._registry(identity).dispatch(
            tool, DecisionAuthority.DECIDE_WITHIN_SCOPE, **arguments)


class AuthorityGovernance:
    """Policy & Governance on DecisionAuthority. Only authorisation exists in harness_core."""

    def __init__(self, grants: dict[str, set[str]],
                 authority: dict[str, DecisionAuthority] | None = None) -> None:
        self._grants = grants
        self._authority = authority or {}

    async def authorize(self, identity: str, capability: str, context: dict) -> dict:
        if capability not in self._grants.get(identity, set()):
            return {"allowed": False, "reason": f"not_granted:{capability}"}
        held = self._authority.get(identity, DecisionAuthority.DECIDE_WITHIN_SCOPE)
        try:
            authority_guard(held, DecisionAuthority.DECIDE_WITHIN_SCOPE, capability)
        except AuthorityViolationError:
            return {"allowed": False, "reason": f"authority:{held.value}"}
        return {"allowed": True, "reason": "allowed"}

    async def approve(self, action: dict, approver: str) -> dict:
        raise NotImplementedError("approval is a graph signal plus a Postgres store, not a call")

    async def check_budget(self, usage: dict, limits: dict) -> dict:
        raise NotImplementedError("CostTracker records spend but does not enforce limits")

    async def lifecycle_state(self, agent_id: str) -> str:
        raise NotImplementedError("LifecycleManager tracks per-run state, not agent suspension")


class AuditObservability:
    """Observability on AuditEmitter, one emitter per run."""

    def __init__(self, agent_name: str = "capability-harness", agent_version: str = "1") -> None:
        self._identity = (agent_name, agent_version)
        self._emitters: dict[str, AuditEmitter] = {}

    async def record(self, event: str, attributes: dict) -> None:
        run_id = attributes["run_id"]
        if run_id not in self._emitters:
            self._emitters[run_id] = AuditEmitter(
                run_id, *self._identity, trace_id=attributes.get("trace_id", ""),
                span_id=uuid4().hex[:16])
        extra = {k: v for k, v in attributes.items() if k not in ("run_id", "trace_id")}
        self._emitters[run_id].emit(event, extra)

    async def events(self, run_id: str) -> list[dict]:
        emitter = self._emitters.get(run_id)
        return [{**e, "event": e["event_type"]} for e in emitter.events()] if emitter else []


class SensorEvaluation:
    """Evaluation on SensorRunner: each expected field becomes one sensor."""

    async def evaluate(self, trajectory: list[dict], expected: dict) -> dict:
        actual = trajectory[-1] if trajectory else {}
        runner = SensorRunner()
        for key, value in expected.items():
            runner.register(key)(lambda out, k=key, v=value: out.get(k) == v)
        results = await runner.run_all(actual)
        return {"passed": runner.sensors_passed(results), "actual": actual, "expected": expected,
                "mismatches": sorted(r.name for r in results if not r.passed)}
