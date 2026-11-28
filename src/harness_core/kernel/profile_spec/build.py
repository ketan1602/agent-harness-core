"""Profile to loop: validate a profile and compose the loop through the public build_loop API.

Fail closed: a profile that fails lint, or declares something this builder cannot enforce, never
yields a loop. Limits, policy, verification, hooks and approvals all come from the profile."""

from __future__ import annotations

from pathlib import Path

from harness_core.kernel.approvals import InMemoryApprovals
from harness_core.kernel.loop import AgentLoop, Limits, StuckDetector, VerifyGate, build_loop
from harness_core.kernel.policy import Rule, TierPolicy
from harness_core.kernel.profile_spec.constants import CORE_HOOKS
from harness_core.kernel.profile_spec.lint import lint
from harness_core.kernel.profile_spec.loader import ProfileLoadError, ProfileRejected, parse_profile
from harness_core.kernel.profile_spec.profile import Profile
from harness_core.kernel.protocols import Approvals, Provider, Telemetry, ToolRegistry
from harness_core.kernel.tools.deferred import SEARCH_TOOL, DeferralConfig, DeferredRegistry

_RANK = {"read": 0, "reversible_write": 1, "irreversible_write": 2}
_STUCK = {
    "warn": "warn",
    "ask": "ask",
    "abort": "abort",
    "abort_and_rollback": "abort",
}  # rollback itself is the orchestrator's job
_SUPPORTED_REQUIRE = ("verify_command_exit_zero",)


def _rule(r) -> Rule:
    scope = set(r.model_extra or {}) - {"argv"}
    if scope and r.action != "deny":
        raise ProfileLoadError(
            f"permission rule for '{r.tool}' uses scope keys {sorted(scope)} this builder cannot "
            "enforce; refusing to widen it to an unscoped rule"
        )
    argv = (r.model_extra or {}).get("argv")
    return Rule(r.tool, tuple(argv) if argv else None)


def _policy(p: Profile, extra_allow: tuple[str, ...] = ()) -> TierPolicy:
    by = {
        a: [_rule(r) for r in p.permissions.rules if r.action == a]
        for a in ("allow", "ask", "deny")
    }
    return TierPolicy([*by["allow"], *extra_allow], by["ask"], by["deny"])


def _check_hooks(p: Profile) -> None:
    extra = [h for h in (p.hooks.chain if p.hooks else CORE_HOOKS) if h not in CORE_HOOKS]
    if extra:  # the loop has no hook registry; a hook that cannot run must not be silently dropped
        raise ProfileLoadError(
            f"hooks {extra} are not wired into the loop (only {list(CORE_HOOKS)} are always on); "
            "refusing to build"
        )


def _check_registry(p: Profile, registry: ToolRegistry) -> None:
    for spec in p.tools:
        tool = registry.get(spec.name)
        if tool is None:
            raise ProfileLoadError(f"profile tool '{spec.name}' is not in the registry")
        if _RANK[str(getattr(tool.risk, "value", tool.risk))] < _RANK[spec.risk_tier]:
            raise ProfileLoadError(
                f"tool '{spec.name}' is registered with a lower risk tier than the profile "
                f"declares ({spec.risk_tier})"
            )


def _verify(p: Profile, verify: VerifyGate | None) -> VerifyGate | None:
    kinds = {k for req in p.verification.require for k in req}
    if kinds - set(_SUPPORTED_REQUIRE):
        raise ProfileLoadError(
            f"verification requirements {sorted(kinds - set(_SUPPORTED_REQUIRE))} cannot be "
            "enforced by this builder"
        )
    if "verify_command_exit_zero" in kinds and verify is None:
        raise ProfileLoadError(
            "profile requires verify_command_exit_zero but no VerifyGate was supplied"
        )
    return verify


def build_loop_from_profile(
    profile: Profile | str | Path,
    provider: Provider,
    registry: ToolRegistry,
    telemetry: Telemetry,
    *,
    verify: VerifyGate | None = None,
    approvals: Approvals | None = None,
    deferral: DeferralConfig | None = None,
    **kw,
) -> AgentLoop:
    """`deferral` turns on deferred tool loading for this loop (one loop, one run: activation
    state lives in the wrapper)."""
    p = parse_profile(profile) if isinstance(profile, (str, Path)) else profile
    if violations := lint(p):
        raise ProfileRejected(violations)
    _check_hooks(p)
    _check_registry(p, registry)
    gate = _verify(p, verify)
    needs_approvals = p.approval_policy is not None or any(
        r.action == "ask" for r in p.permissions.rules
    )
    if needs_approvals and approvals is None:
        approvals = InMemoryApprovals()
    limits = Limits(
        max_steps=p.loop_limits.max_steps,
        max_cost=p.model.cost_cap_usd,
        max_wall_seconds=p.loop_limits.wall_clock_min * 60,
    )
    if deferral is not None:
        grantable = {
            r.tool for r in p.permissions.rules if r.action != "deny"
        }  # the profile's allow/ask tools are the only ones search may activate
        registry = DeferredRegistry(registry, allowed=grantable.__contains__, config=deferral)
    return build_loop(
        provider,
        registry,
        telemetry,
        policy=_policy(p, (SEARCH_TOOL,) if deferral else ()),
        limits=limits,
        stuck=StuckDetector(response=_STUCK[p.loop_limits.on_stuck]),
        verify=gate,
        approvals=approvals,
        **kw,
    )
