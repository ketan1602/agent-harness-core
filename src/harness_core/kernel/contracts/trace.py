"""Trace event contract. run_id doubles as trace_id. Decision D5: no prompt or reply content, only ids, names, counts and codes."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

SCHEMA_VERSION = 1
CONTENT_KEYS = frozenset(
    {"prompt", "reply", "content", "text", "message", "messages", "completion", "output"}
)


class TraceEvent(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    schema_version: int = SCHEMA_VERSION
    run_id: str
    seq: int = Field(ge=0)
    ts: float
    kind: str
    fields: dict[str, str | int | float | bool | None] = Field(default_factory=dict)

    @field_validator("fields")
    @classmethod
    def _no_content(cls, value: dict[str, Any]) -> dict[str, Any]:
        bad = sorted(CONTENT_KEYS & {k.lower() for k in value})
        if bad:
            raise ValueError(f"trace fields must not carry prompt or reply content (D5): {bad}")
        return value
