"""Invocation response, validated at the API boundary: `succeeded_verified` without evidence
is invalid and never leaves the API."""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, model_validator


class Status(StrEnum):
    SUCCEEDED_VERIFIED = "succeeded_verified"
    FAILED_NEEDS_HUMAN = "failed_needs_human"


class InvocationResponse(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    run_id: str
    status: Status
    evidence: tuple[str, ...] = ()
    trace_ref: str
    correlation_id: str | None = None
    caller: str | None = None

    @model_validator(mode="after")
    def _evidence(self) -> "InvocationResponse":
        if self.status is Status.SUCCEEDED_VERIFIED and not any(e.strip() for e in self.evidence):
            raise ValueError("succeeded_verified requires evidence")
        return self
