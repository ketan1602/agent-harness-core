"""Default Policy: tier-aware, deny by default. Irreversible calls always need approval.
Hardline calls are denied and dangerous calls need approval, whatever the rules say."""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

from harness_core.kernel.contracts import RiskTier, ToolCall
from harness_core.kernel.policy.danger import Dangerous
from harness_core.kernel.policy.decide import RuleSet, decide
from harness_core.kernel.policy.guard import apply_guards
from harness_core.kernel.policy.hardline import Hardline
from harness_core.kernel.policy.rules import Rule, as_rule
from harness_core.kernel.protocols import Decision


class TierPolicy:
    def __init__(
        self,
        allow: Iterable[str | Rule] = (),
        ask: Iterable[str | Rule] = (),
        deny: Iterable[str | Rule] = (),
        deny_paths: Iterable[str] = (),
        root: str | Path | None = None,
    ) -> None:
        self._hardline, self._dangerous = Hardline(), Dangerous()  # built-in, not configurable
        self._rules = RuleSet(
            [as_rule(r) for r in allow],
            [as_rule(r) for r in ask],
            [as_rule(r) for r in deny],
            tuple(deny_paths),
            Path(root) if root is not None else None,
        )

    def decide(self, call: ToolCall, risk: RiskTier) -> Decision:
        decision = decide(self._rules, call, risk)
        return apply_guards(call, decision, self._hardline, self._dangerous)
