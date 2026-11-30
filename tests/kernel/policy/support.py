"""Shared helpers for the policy tests. Test doubles only: not measurements."""

from __future__ import annotations

from harness_core.kernel.contracts import RiskTier, ToolCall

READ, REV, IRR = RiskTier.READ, RiskTier.REVERSIBLE_WRITE, RiskTier.IRREVERSIBLE_WRITE


def sh(*argv: str) -> ToolCall:
    return ToolCall(id="c", name="shell", arguments={"argv": list(argv)})


def file_call(**args) -> ToolCall:
    return ToolCall(id="c", name="read_file", arguments=args)


def risk_of(call: ToolCall) -> RiskTier:
    """Minimal stand-in for a shell risk classifier: rm is irreversible, everything else reads."""
    argv = call.arguments.get("argv")
    return IRR if argv and argv[0] == "rm" else READ
