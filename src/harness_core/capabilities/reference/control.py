"""Reference Control plane: Policy & Governance."""
from __future__ import annotations

BLOCKED_STATES = frozenset({"suspended", "retired"})


class ReferenceGovernance:
    """Grants, lifecycle, budgets and approval. Suspended agents are denied everything."""

    def __init__(self, grants: dict[str, set[str]] | None = None,
                 states: dict[str, str] | None = None,
                 approvers: set[str] | None = None) -> None:
        self._grants = grants or {}
        self._states = states or {}
        self._approvers = approvers or set()

    async def authorize(self, identity: str, capability: str, context: dict) -> dict:
        if self._states.get(identity, "active") in BLOCKED_STATES:
            return {"allowed": False, "reason": "agent_suspended"}
        if capability not in self._grants.get(identity, set()):
            return {"allowed": False, "reason": f"not_granted:{capability}"}
        return {"allowed": True, "reason": "allowed"}

    async def approve(self, action: dict, approver: str) -> dict:
        if approver not in self._approvers:
            return {"allowed": False, "reason": "approver_not_authorised", "approver": approver}
        return {"allowed": True, "reason": "approved", "approver": approver}

    async def check_budget(self, usage: dict, limits: dict) -> dict:
        exceeded = sorted(k for k, v in usage.items() if v > limits.get(k, float("inf")))
        reason = "allowed" if not exceeded else f"budget_exceeded:{','.join(exceeded)}"
        return {"allowed": not exceeded, "reason": reason}

    async def lifecycle_state(self, agent_id: str) -> str:
        return self._states.get(agent_id, "active")

    def suspend(self, agent_id: str) -> None:
        self._states[agent_id] = "suspended"
