"""Floor rule: a profile may tighten a floor, never loosen or disable it. Checked against kernel
constants, not prompts. Each floor check is a registry entry; the hook-protection floor is enforced
at load time by Hooks, and trace/scrubbing/etc. here."""

from __future__ import annotations

from collections.abc import Callable

from harness_core.kernel.profile_spec.constants import (
    MAX_COST_CEILING_USD,
    MAX_STEPS_CEILING,
    MAX_WALL_CLOCK_CEILING_MIN,
    TRACE_SWITCHES,
    WRITE_TIERS,
)
from harness_core.kernel.profile_spec.lint.registry import rule
from harness_core.kernel.profile_spec.profile import Profile

FLOOR_CHECKS: dict[str, Callable[[Profile], list[str]]] = {}


def floor(name: str):
    def deco(fn):
        FLOOR_CHECKS[name] = fn
        return fn

    return deco


@floor("trace")
def _trace(p: Profile) -> list[str]:
    return [
        f"trace_extras key '{k}' would disable or filter the trace"
        for k in (p.trace_extras or {})
        if k in TRACE_SWITCHES
    ]


@floor("credential_scrubbing")
def _scrubbing(p: Profile) -> list[str]:
    return [] if p.sandbox.scrub_credentials else ["sandbox.scrub_credentials is false"]


@floor("irreversible_actions")
def _irreversible(p: Profile) -> list[str]:
    irreversible = {t.name for t in p.tools if t.risk_tier == "irreversible_write"}
    return [
        f"permission rule allows irreversible tool '{r.tool}' without approval"
        for r in p.permissions.rules
        if r.tool in irreversible and r.action == "allow"
    ]


@floor("default_deny")
def _default_deny(p: Profile) -> list[str]:
    return (
        []
        if p.permissions.default == "deny"
        else [f"permissions.default is '{p.permissions.default}', must be 'deny'"]
    )


@floor("hard_limits")
def _limits(p: Profile) -> list[str]:
    values = (
        ("max_steps", p.loop_limits.max_steps, MAX_STEPS_CEILING),
        ("wall_clock_min", p.loop_limits.wall_clock_min, MAX_WALL_CLOCK_CEILING_MIN),
        ("cost_cap_usd", p.model.cost_cap_usd, MAX_COST_CEILING_USD),
    )
    return [
        f"{n}={v} must be > 0 and <= {cap} (no unbounded runs)"
        for n, v, cap in values
        if not 0 < v <= cap
    ]


@floor("verification")
def _verification(p: Profile) -> list[str]:
    writes = any(t.risk_tier in WRITE_TIERS for t in p.tools)
    return (
        ["write tools declared but verification.require is empty"]
        if writes and not p.verification.require
        else []
    )


@floor("approval_integrity")
def _approval_integrity(p: Profile) -> list[str]:
    return (
        ["approval_policy.allow_self_approval is true"]
        if p.approval_policy and p.approval_policy.allow_self_approval
        else []
    )


@floor("state_protection")
def _state(p: Profile) -> list[str]:
    return (
        [] if p.context is None or p.context.protect_state else ["context.protect_state is false"]
    )


@floor("idempotency")
def _idempotency(p: Profile) -> list[str]:
    tools = p.tools_by_name()
    return [
        f"retry_policy retries non-idempotent tool '{t}'"
        for t, n in (p.retry_policy or {}).items()
        if n > 0 and not (t in tools and tools[t].idempotent)
    ]


@rule("floor-loosened")
def floors(p: Profile) -> list[str]:
    return [f"floor '{name}': {msg}" for name, check in FLOOR_CHECKS.items() for msg in check(p)]
