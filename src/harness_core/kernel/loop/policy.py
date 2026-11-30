"""Default-deny policy: a tool runs only under an explicit allow rule (the floor)."""

from __future__ import annotations

from collections.abc import Iterable

from harness_core.kernel.contracts import RiskTier, ToolCall
from harness_core.kernel.protocols import Decision


class AllowRulesPolicy:
    def __init__(self, allow: Iterable[str] = (), ask: Iterable[str] = ()) -> None:
        self._allow, self._ask = frozenset(allow), frozenset(ask)

    def decide(self, call: ToolCall, risk: RiskTier) -> Decision:
        if call.name in self._allow:
            return "allow"
        return "ask" if call.name in self._ask else "deny"
