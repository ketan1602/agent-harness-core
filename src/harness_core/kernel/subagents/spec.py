"""Subagent contracts: the spec a parent declares, the parent's loop config a child inherits from,
and the structured result."""

from __future__ import annotations

import time
from dataclasses import dataclass, field

from harness_core.kernel.loop.limits import Clock, Limits
from harness_core.kernel.protocols import Approvals, Policy, Provider, Telemetry, ToolRegistry


class SubagentRefused(Exception):
    """The spec cannot be spawned (for example it names a tool the parent does not have)."""


@dataclass(frozen=True)
class SubagentSpec:
    name: str
    instructions: str
    tools: tuple[str, ...] = ()  # allowlist; must be a subset of the parent's tools
    limits: Limits | None = None  # requested ceiling; always capped by what the parent has left


@dataclass
class ParentConfig:
    """What the child inherits. `policy` and `approvals` are the parent's own objects (floors and
    the same approval store). `used_*` is what the parent run has already consumed; `trace_seq`
    is the parent's next trace sequence number."""

    provider: Provider
    tools: ToolRegistry
    telemetry: Telemetry
    policy: Policy
    approvals: Approvals
    run_id: str
    actor: str = "agent"
    limits: Limits = field(default_factory=Limits)
    used_steps: int = 0
    used_cost: float = 0.0
    used_tokens: int = 0
    used_seconds: float = 0.0
    trace_seq: int = 0
    clock: Clock = time.time


@dataclass(frozen=True)
class SubagentResult:
    status: str  # the child run status: completed | stopped | awaiting_approval | verify_failed
    stop_reason: str
    summary: str
    evidence: tuple[str, ...]  # one entry per tool call: "<tool> <call_id> ok|error"; never output
    tokens: int
    cost: float
    steps: int
    trace_ref: str  # the child run_id in the shared trace
    parent_trace_seq: int  # the parent's next trace seq after the spawn and result events
    approval_request_id: str | None = None
