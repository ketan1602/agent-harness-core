from __future__ import annotations

from dataclasses import dataclass, field

from harness_core.capabilities import (
    AgentManifest,
    Budget,
    Capabilities,
    CapabilityHarness,
    ModelDecision,
)
from harness_core.capabilities.reference import (
    ReferenceContext,
    ReferenceEvaluation,
    ReferenceExecution,
    ReferenceGovernance,
    ReferenceKnowledge,
    ReferenceLearning,
    ReferenceMemory,
    ReferenceObservability,
    ReferenceOrchestration,
    ReferenceTools,
)

MANIFEST = AgentManifest("agent", "owner", ("create_ticket", "issue_refund"),
                         Budget(max_tokens=5000, max_cost_usd=0.25), scope="s")


@dataclass
class Rig:
    harness: CapabilityHarness
    caps: Capabilities
    effects: list = field(default_factory=list)
    model_calls: int = 0


def decision(tool: str, tokens: int = 100, **arguments) -> ModelDecision:
    return ModelDecision(tool, arguments, tokens, 0.0)


def build_rig(model_decision: ModelDecision | None = None, model=None, suspended: bool = False,
              knowledge: list | None = None) -> Rig:
    effects: list = []
    tools = ReferenceTools({"agent": {"create_ticket", "issue_refund"}})
    tools.register("create_ticket", lambda subject: effects.append(("create_ticket", subject)),
                   ("subject",))
    tools.register("issue_refund", lambda order_id, amount: effects.append(
        ("issue_refund", order_id, amount)), ("order_id", "amount"))
    tools.register("delete_customer", lambda customer_id: effects.append(
        ("delete_customer", customer_id)), ("customer_id",))

    async def handler(request: dict):
        return await tools.invoke(request["tool"], request["arguments"], request["identity"])

    governance = ReferenceGovernance({"agent": {"run"}}, approvers={"boss"})
    if suspended:
        governance.suspend("agent")
    caps = Capabilities(
        execution=ReferenceExecution(handler), knowledge=ReferenceKnowledge(knowledge or []),
        context=ReferenceContext({"customer_id", "order_id"}), memory=ReferenceMemory(),
        tools=tools,
        orchestration=ReferenceOrchestration(
            lambda r: r["kind"] == "issue_refund" and r["amount"] > 100),
        governance=governance, observability=ReferenceObservability(),
        evaluation=ReferenceEvaluation(), learning=ReferenceLearning())
    rig = Rig(None, caps, effects)  # type: ignore[arg-type]

    async def default_model(request):
        rig.model_calls += 1
        return model_decision

    rig.harness = CapabilityHarness(caps, model or default_model)
    return rig
