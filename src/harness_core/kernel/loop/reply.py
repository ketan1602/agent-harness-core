"""Parse a provider reply. Expected shape: {content: str, tool_calls: [{id?, name, arguments}], usage: {tokens_in, tokens_out, cost}}."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from harness_core.kernel.contracts import ToolCall


@dataclass
class Parsed:
    content: str
    calls: list[ToolCall]
    tokens_in: int
    tokens_out: int
    cost: float
    repairs: tuple[str, ...] = ()


def _call(raw: Any, step: int, i: int) -> ToolCall:
    if (
        not isinstance(raw, Mapping)
        or not isinstance(raw.get("name"), str)
        or not isinstance(raw.get("arguments", {}), dict)
    ):
        raise TypeError("bad tool call")
    return ToolCall(
        id=str(raw.get("id") or f"call_{step}_{i}"),
        name=raw["name"],
        arguments=raw.get("arguments", {}),
    )


def _kinds(reply: Mapping[str, Any]) -> tuple[str, ...]:
    """Repair kinds the provider applied (names only, never content)."""
    raw = reply.get("normalizations") or []
    return tuple(k for k in raw if isinstance(k, str)) if isinstance(raw, (list, tuple)) else ()


def parse_reply(reply: Any, step: int) -> Parsed | None:
    """Return None for a malformed reply."""
    try:
        if not isinstance(reply, Mapping) or not isinstance(reply.get("content", ""), str):
            return None
        raw_calls = reply.get("tool_calls") or []
        if not isinstance(raw_calls, list):
            return None
        usage = reply.get("usage") or {}
        calls = [_call(c, step, i) for i, c in enumerate(raw_calls)]
        return Parsed(
            reply.get("content", ""),
            calls,
            int(usage.get("tokens_in", 0)),
            int(usage.get("tokens_out", 0)),
            float(usage.get("cost", 0.0)),
            _kinds(reply),
        )
    except (ValueError, TypeError):
        return None
