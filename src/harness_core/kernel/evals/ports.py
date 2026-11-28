"""Harness ports. Every harness shares `Harness.run`; the agent, judge and result sink are
structural so real clients plug in without an import."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from harness_core.kernel.evals.case import Case, Suite
from harness_core.kernel.evals.result import CaseResult
from harness_core.kernel.state import WorkspaceState


@dataclass(frozen=True)
class Reply:
    text: str = ""
    refused: bool = False
    tool_calls: tuple[str, ...] = ()  # names, in call order
    tokens_in: int = 0
    tokens_out: int = 0
    cost: float = 0.0
    calls: tuple[tuple[str, dict], ...] = ()  # (name, arguments), in call order; for tool_args
    state: WorkspaceState | None = None  # needed by changed_files, unchanged, verify_exit
    steps: int | None = None  # model steps taken; max_steps falls back to the tool-call count


@dataclass(frozen=True)
class Verdict:
    passed: bool
    reason: str = ""
    tokens_in: int = 0
    tokens_out: int = 0
    cost: float = 0.0


class AgentUnderTest(Protocol):
    def respond(self, case: Case) -> Reply: ...


class Judge(Protocol):
    model: str

    def grade(self, rubric: str, case: Case, reply: Reply) -> Verdict: ...


class ResultSink(Protocol):
    def record_eval_result(self, result: CaseResult) -> None: ...


@dataclass(frozen=True)
class Target:
    agent_id: str
    agent_version: str
    model: str
    agent: AgentUnderTest


@dataclass(frozen=True)
class Budget:
    """Local stop for an eval run; the model provider's own budget is the authoritative cap."""

    max_tokens: int
    max_cost: float


class Harness(Protocol):
    name: str

    def run(self, suite: Suite, target: Target, trace_id: str) -> list[CaseResult]: ...
