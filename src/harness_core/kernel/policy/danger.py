"""The dangerous-pattern list: calls that need an approval even when an allow rule matches.
Unlike the hardline list, an approval lifts it."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from harness_core.kernel.contracts import ToolCall
from harness_core.kernel.policy.danger_data import DANGER_ROWS
from harness_core.kernel.policy.matcher import Hit, Matcher
from harness_core.kernel.policy.patterns import compile_table


@dataclass(frozen=True)
class DangerHit(Hit):
    """Stable rule_id and a category. Never the matched text or the arguments."""


class Dangerous(Matcher):
    hit_type = DangerHit

    def __init__(self) -> None:
        super().__init__(compile_table(DANGER_ROWS))

    def check(self, call: ToolCall, tool: Any | None = None) -> DangerHit | None:
        hit = self._check(call, tool)
        return hit if isinstance(hit, DangerHit) else None
