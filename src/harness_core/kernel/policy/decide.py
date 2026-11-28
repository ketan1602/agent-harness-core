"""The policy decision as a pure function of (rules, call, risk, workspace root).

No I/O except path resolution. Order: deny rule or path violation -> deny; no allow/ask rule ->
deny (default); irreversible tier -> ask; ask rule -> ask; shell syntax -> ask; allow.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from harness_core.kernel.contracts import RiskTier, ToolCall
from harness_core.kernel.policy.paths import violation
from harness_core.kernel.policy.rules import Rule, has_shell_syntax
from harness_core.kernel.protocols import Decision


@dataclass(frozen=True)
class RuleSet:
    allow: Sequence[Rule] = ()
    ask: Sequence[Rule] = ()
    deny: Sequence[Rule] = ()
    deny_paths: Sequence[str] = ()
    root: Path | None = None


def decide(rules: RuleSet, call: ToolCall, risk: RiskTier) -> Decision:
    if any(r.matches(call) for r in rules.deny):
        return "deny"
    if rules.root is not None and violation(rules.root.resolve(), call.arguments, rules.deny_paths):
        return "deny"
    asked = any(r.matches(call) for r in rules.ask)
    if not asked and not any(r.matches(call) for r in rules.allow):
        return "deny"
    needs_ask = asked or risk is RiskTier.IRREVERSIBLE_WRITE or has_shell_syntax(call.arguments)
    return "ask" if needs_ask else "allow"
