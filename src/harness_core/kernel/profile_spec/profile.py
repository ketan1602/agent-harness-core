"""The Profile model: required sections are required fields, so a missing one means the profile
does not load (fail closed)."""

from __future__ import annotations

from typing import Any

from pydantic import ConfigDict

from harness_core.kernel.profile_spec.sections import (
    ApprovalPolicy,
    ContextSpec,
    Escalation,
    EvalCase,
    Hooks,
    LoopLimits,
    ModelSpec,
    OnlineEval,
    Permissions,
    Rollback,
    Sandbox,
    Scope,
    Skills,
    StopConditions,
    ToolSpec,
    Verification,
    _Strict,
)


class Profile(_Strict):
    model_config = ConfigDict(extra="forbid", frozen=True)
    # compared with the supported set by the linter, so the rejection is reported with the others
    contract_version: int
    name: str
    owner: str
    purpose_and_scope: Scope
    model: ModelSpec
    tools: list[ToolSpec]
    permissions: Permissions
    sandbox: Sandbox
    loop_limits: LoopLimits
    verification: Verification
    stop_conditions: StopConditions
    escalation: Escalation
    eval_cases: list[EvalCase]
    online_eval: OnlineEval
    approval_policy: ApprovalPolicy | None = None
    rollback: Rollback | None = None
    context: ContextSpec | None = None
    retry_policy: dict[str, int] | None = None
    hooks: Hooks | None = None
    skills: Skills | None = None
    subagents: list[dict[str, Any]] | None = None
    cross_profile_calls: list[dict[str, Any]] | None = None
    trace_extras: dict[str, Any] | None = None

    def tools_by_name(self) -> dict[str, ToolSpec]:
        return {t.name: t for t in self.tools}
