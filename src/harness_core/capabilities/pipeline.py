"""CapabilityHarness: composes the ten capabilities into one mediated run."""
from __future__ import annotations

import inspect
from collections.abc import Callable
from dataclasses import dataclass
from uuid import uuid4

from harness_core.capabilities.approval import ApprovalGate
from harness_core.capabilities.contracts import (
    ContextHarness,
    EvaluationHarness,
    ExecutionHarness,
    KnowledgeHarness,
    LearningHarness,
    MemoryHarness,
    ObservabilityHarness,
    OrchestrationHarness,
    PolicyGovernanceHarness,
    ToolHarness,
)
from harness_core.capabilities.types import (
    AgentManifest,
    Model,
    ModelDecision,
    ModelRequest,
    RunRequest,
    RunResult,
)


@dataclass
class Capabilities:
    execution: ExecutionHarness
    knowledge: KnowledgeHarness
    context: ContextHarness
    memory: MemoryHarness
    tools: ToolHarness
    orchestration: OrchestrationHarness
    governance: PolicyGovernanceHarness
    observability: ObservabilityHarness
    evaluation: EvaluationHarness
    learning: LearningHarness


@dataclass(frozen=True)
class _Run:
    manifest: AgentManifest
    request: RunRequest
    trace_id: str


class CapabilityHarness:
    """Prepare -> Execute -> Observe. Evaluation and Learning run off the request path.

    Distinct from harness_core.AgentHarness, which wraps a LangGraph graph: this composes
    the ten capability contracts around a model's decision.
    """

    def __init__(self, capabilities: Capabilities, model: Model) -> None:
        self._caps = capabilities
        self._model = model
        self._gate = ApprovalGate(capabilities.orchestration, capabilities.governance)

    async def run(self, manifest: AgentManifest, request: RunRequest) -> RunResult:
        run = _Run(manifest, request, uuid4().hex)
        await self._emit(run, "run.started", owner=manifest.owner)
        gate = await self._caps.governance.authorize(manifest.agent_id, "run", {})
        if not gate["allowed"]:
            return await self._stop(run, "blocked", gate["reason"])
        try:
            decision = await self._decide(run)
        except Exception as exc:  # noqa: BLE001 - the model is untrusted: reported, not raised
            return await self._stop(run, "failed", f"model_error: {type(exc).__name__}: {exc}")
        verdict = await self._pre_flight(run, decision)
        if verdict is not None:
            return await self._stop(run, verdict[0], verdict[1], decision)
        return await self._execute(run, decision)

    async def _decide(self, run: _Run) -> ModelDecision:
        scope, task = run.manifest.scope, run.request.task
        knowledge = await self._caps.knowledge.retrieve(task, scope)
        memories = await self._caps.memory.recall(task, scope)
        context = await self._caps.context.assemble(run.request.context, knowledge, memories)
        await self._emit(run, "context.assembled", keys=sorted(context["request"]),
                         knowledge=len(knowledge), memories=len(memories))
        return await self._model(ModelRequest(task, context))

    async def _pre_flight(self, run: _Run, decision: ModelDecision) -> tuple[str, str] | None:
        call = await self._caps.tools.check(
            decision.tool, decision.arguments, run.manifest.agent_id)
        if not call["allowed"]:
            return "blocked", call["reason"]
        budget = run.manifest.budget
        spend = await self._caps.governance.check_budget(
            {"tokens": decision.tokens, "cost_usd": decision.cost_usd},
            {"tokens": budget.max_tokens, "cost_usd": budget.max_cost_usd})
        if not spend["allowed"]:
            return "terminated", spend["reason"]
        route = await self._caps.orchestration.route({"kind": decision.tool, **decision.arguments})
        if route != "approval":
            return None
        await self._gate.pause(run.trace_id, run.manifest.agent_id, run.request.task, decision)
        return "awaiting_approval", "approval_required"

    async def resume(self, manifest: AgentManifest, run_id: str, approver: str,
                     approve: bool = True) -> RunResult:
        """A human decides a paused run. Only an authorised approver can; a refused attempt leaves
        the run pending, and a decided run cannot be executed twice."""
        verdict = await self._gate.decide(run_id, manifest.agent_id, approver, approve)
        run = _Run(manifest, RunRequest(verdict.task), run_id)
        await self._emit(run, f"run.{verdict.kind}", approver=approver, reason=verdict.reason)
        if verdict.kind == "approved":
            return await self._execute(run, verdict.decision)
        status = {"rejected": "rejected", "refused": "awaiting_approval"}.get(verdict.kind, "failed")
        return RunResult(status, None, verdict.reason, False, 0, 0.0, run_id)

    async def _execute(self, run: _Run, decision: ModelDecision) -> RunResult:
        call = {"tool": decision.tool, "arguments": decision.arguments,
                "identity": run.manifest.agent_id}
        try:
            result = await self._caps.execution.execute(call)
        except Exception as exc:  # noqa: BLE001 - tool code is untrusted: reported, not raised
            return await self._stop(run, "failed", f"{type(exc).__name__}: {exc}", decision,
                                    tool_executed=True)
        await self._caps.memory.remember(
            {"task": run.request.task, "tool": decision.tool}, run.manifest.scope)
        await self._emit(run, "run.completed", tool=decision.tool, attempts=result["attempts"])
        return RunResult("completed", result["output"], None, True, decision.tokens,
                         decision.cost_usd, run.trace_id, result["attempts"])

    async def _stop(self, run: _Run, status: str, reason: str,
                    decision: ModelDecision | None = None, tool_executed: bool = False) -> RunResult:
        await self._emit(run, f"run.{status}", reason=reason)
        tokens = decision.tokens if decision else 0
        cost = decision.cost_usd if decision else 0.0
        return RunResult(status, None, reason, tool_executed, tokens, cost, run.trace_id)

    async def _emit(self, run: _Run, event: str, **attributes) -> None:
        await self._caps.observability.record(event, {
            "run_id": run.trace_id, "trace_id": run.trace_id,
            "agent_id": run.manifest.agent_id, **attributes})


async def direct_run(model: Model, tools: dict[str, Callable], request: RunRequest):
    """The unmediated path: same model, same tools, no policy, budget, context filter or trace."""
    decision = await model(ModelRequest(request.task, dict(request.context)))
    result = tools[decision.tool](**decision.arguments)
    return await result if inspect.isawaitable(result) else result
