"""The Enterprise Agentic Harness Model: ten capabilities in three planes."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Capability:
    number: int
    key: str
    name: str
    plane: str
    phase: str


CAPABILITIES = (
    Capability(1, "execution", "Execution", "Runtime", "Execute"),
    Capability(2, "knowledge", "Knowledge", "Runtime", "Prepare"),
    Capability(3, "context", "Context", "Runtime", "Prepare"),
    Capability(4, "memory", "Memory", "Runtime", "Prepare"),
    Capability(5, "tools", "Tools", "Runtime", "Execute"),
    Capability(6, "orchestration", "Orchestration", "Runtime", "Execute"),
    Capability(7, "governance", "Policy & Governance", "Control", "Prepare/Execute"),
    Capability(8, "observability", "Observability", "Assurance", "Observe"),
    Capability(9, "evaluation", "Evaluation", "Assurance", "Evaluate"),
    Capability(10, "learning", "Learning", "Assurance", "Improve"),
)

PLANES = ("Runtime", "Control", "Assurance")
LOOP = ("Prepare", "Execute", "Observe", "Evaluate", "Improve")


def capability(key: str) -> Capability:
    return next(c for c in CAPABILITIES if c.key == key)
