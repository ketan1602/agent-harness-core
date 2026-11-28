"""Token and cost accounting from the reply's usage field. Cost only when the endpoint reports it."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Usage:
    tokens_in: int = 0
    tokens_out: int = 0
    cost: float | None = None

    def add(self, other: Usage) -> Usage:
        if self.cost is None and other.cost is None:
            cost = None
        else:
            cost = (self.cost or 0.0) + (other.cost or 0.0)
        return Usage(self.tokens_in + other.tokens_in, self.tokens_out + other.tokens_out, cost)

    def as_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"tokens_in": self.tokens_in, "tokens_out": self.tokens_out}
        if self.cost is not None:
            out["cost"] = self.cost
        return out


def parse_usage(data: Mapping[str, Any]) -> Usage:
    usage = data.get("usage") or {}
    cost = usage.get("cost", data.get("cost"))
    return Usage(
        int(usage.get("prompt_tokens", 0)),
        int(usage.get("completion_tokens", 0)),
        float(cost) if isinstance(cost, (int, float)) else None,
    )
