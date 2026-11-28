"""Section models of the profile spec. Unknown keys are rejected: a typo never loosens anything."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from harness_core.kernel.profile_spec.constants import CORE_HOOKS


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Scope(_Strict):
    may: list[str] = Field(min_length=1)
    may_not: list[str]


class ModelSpec(_Strict):
    primary: str
    fallback: str
    cost_cap_usd: float


class ToolSpec(_Strict):
    name: str
    risk_tier: Literal["read", "reversible_write", "irreversible_write"]
    idempotent: bool = False
    input_schema: dict[str, Any] | None = None


class PermissionRule(BaseModel):
    model_config = ConfigDict(
        extra="allow", frozen=True
    )  # scope keys (env, path, url) are profile-defined
    tool: str
    action: Literal["allow", "ask", "deny"]


class Permissions(_Strict):
    # must be "deny"; checked by the floors rule so the profile loads and the violation is reported
    default: str
    rules: list[PermissionRule] = []
    modes: list[str] = ["default"]


class Sandbox(_Strict):
    backend: str
    network: list[str] = []
    filesystem: list[str] = []
    credentials: str
    scrub_credentials: bool = True


class LoopLimits(_Strict):
    max_steps: int
    wall_clock_min: float
    on_stuck: Literal["warn", "ask", "abort", "abort_and_rollback"]


class Verification(_Strict):
    require: list[dict[str, Any]] = []


class StopConditions(_Strict):
    success: str
    failure: str


class Escalation(_Strict):
    on_rollback_failure: str | None = None
    on_needs_human: str | None = None


class ApprovalPolicy(_Strict):
    triggers: list[str] = Field(min_length=1)
    approvers: list[str] = Field(min_length=1)
    timeout_min: float
    allow_self_approval: bool = False


class Rollback(_Strict):
    handler: str
    test: str


class EvalCase(_Strict):
    name: str
    known_bad: bool = False


class OnlineEval(_Strict):
    sample_rate: float = Field(ge=0, le=1)
    always_sample: list[str] = []


class ContextSpec(_Strict):
    instruction_files: list[str] = []
    protect_state: bool = True


class Skills(_Strict):
    allow: dict[
        str, str
    ]  # skill name -> sha256 of its SKILL.md; only these load, and only if the file still matches


class Hooks(_Strict):
    chain: list[str]  # the full ordered chain; must begin with the core-owned hooks in kernel order

    @field_validator("chain")
    @classmethod
    def _core_prefix(cls, chain: list[str]) -> list[str]:
        if tuple(chain[: len(CORE_HOOKS)]) != CORE_HOOKS:
            raise ValueError(
                f"core-owned hooks {list(CORE_HOOKS)} must lead the chain, unremoved and in order; "
                f"got {chain}"
            )
        return chain
