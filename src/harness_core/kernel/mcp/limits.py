"""Operator-set bounds on everything a server controls."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class McpLimits:
    max_result_chars: int = 20_000
    call_timeout: float = 30.0
    max_description_chars: int = 500
    max_schema_chars: int = 8_000
    max_tools: int = 200

    def __post_init__(self) -> None:
        if min(self.max_result_chars, self.max_description_chars, self.max_tools) < 1:
            raise ValueError("McpLimits character and tool limits must be >= 1")
        if self.call_timeout <= 0 or self.max_schema_chars < 64:
            raise ValueError("McpLimits needs call_timeout > 0 and max_schema_chars >= 64")
