from __future__ import annotations

from pydantic import BaseModel, Field


class AgentContract(BaseModel):
    """Defines an agent's bounded mandate before execution starts.

    Closes the gap between I/O schema validation (structural) and goal
    validation (semantic): goal, constraints, and done_when are recorded
    in the audit trail so every run can be evaluated against its original
    mandate — not just whether output matched a schema.

    Usage:
        contract = AgentContract(
            goal="Summarise the incident report in under 200 words",
            constraints=["Do not include PII", "Stay under 200 words"],
            done_when=["Summary present in output", "Word count <= 200"],
        )
        harness = AgentHarness(..., contract=contract)
    """

    goal: str
    constraints: list[str] = Field(default_factory=list)
    done_when: list[str] = Field(default_factory=list)

    def as_audit_payload(self) -> dict:
        return {
            "goal": self.goal,
            "constraints": self.constraints,
            "done_when": self.done_when,
        }
