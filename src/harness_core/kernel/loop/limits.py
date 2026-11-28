"""Hard limits (kernel floor) and the stuck-call detector."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass

from harness_core.kernel.contracts import ToolCall
from harness_core.kernel.loop import result as r


@dataclass(frozen=True)
class Limits:
    max_steps: int = 25
    max_cost: float = 1.0
    max_wall_seconds: float = 300.0
    max_malformed: int = 3
    max_tokens: int = (
        200_000  # in+out; the gateway is authoritative for tokens even when it reports no cost
    )

    def breached(self, steps: int, cost: float, elapsed: float, tokens: int = 0) -> str | None:
        checks = (
            (steps >= self.max_steps, r.MAX_STEPS),
            (cost >= self.max_cost, r.MAX_COST),
            (elapsed >= self.max_wall_seconds, r.WALL_CLOCK),
            (tokens >= self.max_tokens, r.MAX_TOKENS),
        )
        return next((reason for hit, reason in checks if hit), None)


def call_hash(call: ToolCall) -> str:
    return hashlib.sha256(
        f"{call.name}\0{json.dumps(call.arguments, sort_keys=True, default=str)}".encode()
    ).hexdigest()[:16]


class StuckDetector:
    """Triggers when `threshold` identical consecutive calls are seen. response: warn | ask | abort (default abort)."""

    def __init__(self, threshold: int = 3, response: str = "abort") -> None:
        if response not in ("warn", "ask", "abort"):
            raise ValueError(f"unknown stuck response: {response}")
        self.threshold, self.response = threshold, response
        self._last, self._n = "", 0

    def fresh(self) -> StuckDetector:
        return StuckDetector(self.threshold, self.response)

    def observe(self, call: ToolCall) -> bool:
        h = call_hash(call)
        self._n = self._n + 1 if h == self._last else 1
        self._last = h
        if self._n >= self.threshold:
            self._n = 0
            return True
        return False


Clock = Callable[[], float]
