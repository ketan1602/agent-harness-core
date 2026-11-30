"""Composition: wires the loop from protocols. The only place that picks defaults."""

from __future__ import annotations

from collections.abc import Iterable

from harness_core.kernel.approvals import InMemoryApprovals
from harness_core.kernel.loop.agent import AgentLoop
from harness_core.kernel.loop.limits import Limits, StuckDetector
from harness_core.kernel.policy import TierPolicy
from harness_core.kernel.protocols import Approvals, Policy, Provider, Telemetry, ToolRegistry


def build_loop(
    provider: Provider,
    tools: ToolRegistry,
    telemetry: Telemetry,
    *,
    allow: Iterable[str] = (),
    ask: Iterable[str] = (),
    policy: Policy | None = None,
    approvals: Approvals | None = None,
    limits: Limits | None = None,
    stuck: StuckDetector | None = None,
    **kw,
) -> AgentLoop:
    """Default policy is TierPolicy: no allow rules means nothing executes (default deny), and
    irreversible calls always need approval."""
    return AgentLoop(
        provider,
        tools,
        policy or TierPolicy(allow, ask),
        telemetry,
        limits,
        stuck,
        approvals=approvals or InMemoryApprovals(),
        **kw,
    )
