"""Structural lint rules (all but the floor rule)."""

from __future__ import annotations

from harness_core.kernel.profile_spec.constants import (
    MIN_SAMPLE_RATE,
    SUPPORTED_CONTRACT_VERSIONS,
    WRITE_TIERS,
)
from harness_core.kernel.profile_spec.lint.registry import rule
from harness_core.kernel.profile_spec.profile import Profile


@rule("write-tools-need-rollback")
def write_tools_need_rollback(p: Profile) -> list[str]:
    if not any(t.risk_tier in WRITE_TIERS for t in p.tools):
        return []
    r = p.rollback
    return (
        []
        if r and r.handler.strip() and r.test.strip()
        else ["write tools declared but rollback handler or rollback test is missing"]
    )


@rule("irreversible-needs-approval-policy")
def irreversible_needs_approval(p: Profile) -> list[str]:
    bad = [t.name for t in p.tools if t.risk_tier == "irreversible_write"]
    return (
        [f"irreversible tools {bad} declared without an approval_policy"]
        if bad and p.approval_policy is None
        else []
    )


@rule("undefined-tool-in-permission")
def undefined_tool_in_permission(p: Profile) -> list[str]:
    known = p.tools_by_name()
    return [
        f"permission rule references undefined tool '{r.tool}'"
        for r in p.permissions.rules
        if r.tool not in known
    ]


@rule("eval-cases")
def eval_cases(p: Profile) -> list[str]:
    if not p.eval_cases:
        return ["no eval cases"]
    return [] if any(c.known_bad for c in p.eval_cases) else ["no known-bad eval case"]


@rule("online-eval")
def online_eval(p: Profile) -> list[str]:
    """A baseline random sample of at least 5 percent AND a non-empty always-sample list."""
    rate, msgs = p.online_eval.sample_rate, []
    if rate < MIN_SAMPLE_RATE:
        msgs.append(f"online_eval.sample_rate {rate} is below baseline {MIN_SAMPLE_RATE}")
    if not p.online_eval.always_sample:
        msgs.append("online_eval.always_sample is empty")
    return msgs


@rule("contract-version")
def contract_version(p: Profile) -> list[str]:
    if p.contract_version in SUPPORTED_CONTRACT_VERSIONS:
        return []
    supported = list(SUPPORTED_CONTRACT_VERSIONS)
    return [f"unsupported contract_version {p.contract_version}; supported: {supported}"]
