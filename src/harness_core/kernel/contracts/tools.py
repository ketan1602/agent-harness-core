"""Tool-call contracts: a call, its result (failure is distinct from a valid empty result), and the risk tier."""

from __future__ import annotations

from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, model_validator


class RiskTier(StrEnum):
    READ = "read"
    REVERSIBLE_WRITE = "reversible_write"
    IRREVERSIBLE_WRITE = "irreversible_write"


class ToolCall(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    id: str
    name: str
    arguments: dict[str, Any]


class ToolResult(BaseModel):
    """status 'ok' with empty content is a valid empty result; status 'error' is a tool failure and must say why."""

    model_config = ConfigDict(frozen=True, extra="forbid")
    call_id: str
    status: Literal["ok", "error"]
    content: str = ""
    error: str | None = None

    @model_validator(mode="after")
    def _check(self) -> ToolResult:
        if self.status == "error" and not self.error:
            raise ValueError("a failed tool result must carry an error message")
        if self.status == "ok" and self.error is not None:
            raise ValueError("an ok tool result must not carry an error")
        return self

    @property
    def failed(self) -> bool:
        return self.status == "error"
