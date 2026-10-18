"""Human-in-the-loop approval: pause a run at a gate, resume it when a human decides."""
from __future__ import annotations

from dataclasses import asdict, dataclass

from harness_core.capabilities.contracts import OrchestrationHarness, PolicyGovernanceHarness
from harness_core.capabilities.types import ModelDecision


@dataclass(frozen=True)
class Verdict:
    kind: str  # approved | rejected | refused | missing | resolved | wrong_agent
    reason: str
    decision: ModelDecision | None = None
    task: str = ""


class ApprovalGate:
    """Parks a run's real decision in a checkpoint and releases it only for an authorised human.

    A refused attempt (an unauthorised approver) leaves the run pending. A decided run is marked
    resolved before it executes, so a second attempt cannot execute it twice.
    """

    def __init__(self, orchestration: OrchestrationHarness,
                 governance: PolicyGovernanceHarness) -> None:
        self._orchestration = orchestration
        self._governance = governance

    async def pause(self, run_id: str, agent_id: str, task: str, decision: ModelDecision) -> None:
        await self._orchestration.checkpoint(run_id, {
            "status": "pending", "agent_id": agent_id, "task": task,
            "action": {"tool": decision.tool, "arguments": decision.arguments},
            "decision": asdict(decision)})

    async def decide(self, run_id: str, agent_id: str, approver: str, approve: bool) -> Verdict:
        state = await self._orchestration.load_checkpoint(run_id)
        if state is None:
            return Verdict("missing", "no_pending_approval")
        if state["agent_id"] != agent_id:
            return Verdict("wrong_agent", "wrong_agent")
        if state["status"] != "pending":
            return Verdict("resolved", "already_resolved", task=state["task"])
        verdict = await self._governance.approve(state["action"], approver)
        if not verdict["allowed"]:
            return Verdict("refused", verdict["reason"], task=state["task"])
        await self._orchestration.checkpoint(run_id, {
            **state, "status": "resolved", "approver": approver, "approved": approve})
        return Verdict("approved" if approve else "rejected",
                       "approved" if approve else "rejected_by_human",
                       ModelDecision(**state["decision"]), state["task"])
