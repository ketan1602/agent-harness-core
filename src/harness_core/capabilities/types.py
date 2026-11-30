"""Plain data types shared by the contracts, the harness and the scenario."""
from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Budget:
    max_tokens: int = 5000
    max_cost_usd: float = 0.25


@dataclass(frozen=True)
class AgentManifest:
    agent_id: str
    owner: str
    allowed_tools: tuple[str, ...]
    budget: Budget = field(default_factory=Budget)
    scope: str = "default"


@dataclass(frozen=True)
class ModelRequest:
    task: str
    context: dict = field(default_factory=dict)


@dataclass(frozen=True)
class ModelDecision:
    tool: str
    arguments: dict
    tokens: int = 0
    cost_usd: float = 0.0


@dataclass(frozen=True)
class RunRequest:
    task: str
    context: dict = field(default_factory=dict)


@dataclass(frozen=True)
class RunResult:
    status: str  # completed | blocked | terminated | awaiting_approval | rejected | failed
    output: object | None
    reason: str | None
    tool_executed: bool
    tokens: int
    cost_usd: float
    trace_id: str
    attempts: int = 0


Model = Callable[[ModelRequest], Awaitable[ModelDecision]]
