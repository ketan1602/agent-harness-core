"""Request bodies. Structure only; unknown fields are rejected."""

from pydantic import BaseModel, ConfigDict, Field

CORRELATION_ID = Field(default=None, pattern=r"^[A-Za-z0-9._:\-]{1,128}$")


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class BudgetBody(_Body):
    max_steps: int | None = None
    max_tokens: int | None = None
    max_cost: float | None = None
    max_wall_s: float | None = None


class StartRun(_Body):
    owner: str
    actor: str
    workflow_hash: str
    deadline_s: float | None = None
    dedupe_key: str | None = None
    budget: BudgetBody | None = None
    # `caller` is never a body field: it is the authenticated subject
    correlation_id: str | None = CORRELATION_ID


class SignalBody(_Body):
    name: str
    signal_id: str
    payload_ref: str | None = None
