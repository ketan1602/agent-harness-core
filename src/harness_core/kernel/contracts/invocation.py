"""Invoke API contract. A succeeded_verified response must carry evidence; that is the verify-gate floor at the type level."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, model_validator


class InvocationStatus(StrEnum):
    SUCCEEDED_VERIFIED = "succeeded_verified"
    FAILED_CLEANED_UP = "failed_cleaned_up"
    FAILED_NEEDS_HUMAN = "failed_needs_human"
    DENIED_BY_POLICY = "denied_by_policy"


class InvocationRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    task: str = Field(min_length=1)
    profile: str = Field(min_length=1)
    run_id: str | None = None


class InvocationResponse(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    run_id: str
    status: InvocationStatus
    evidence: tuple[str, ...] = ()
    detail: str = ""

    @model_validator(mode="after")
    def _evidence(self) -> InvocationResponse:
        if self.status is InvocationStatus.SUCCEEDED_VERIFIED and not any(
            e.strip() for e in self.evidence
        ):
            raise ValueError("succeeded_verified requires evidence")
        return self
