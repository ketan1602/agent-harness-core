"""Approval request contract. Bound to one exact call by call_hash; the approver is recorded and is never the run's actor."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict

ApprovalStatus = Literal["pending", "granted", "denied", "consumed", "expired"]


class ApprovalRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    id: str
    run_id: str
    tool: str
    call_id: str
    call_hash: str  # full sha256 hex of tool name + canonical arguments
    actor: str  # identity the run acts as; may not approve its own request
    status: ApprovalStatus = "pending"
    approver: str | None = None
