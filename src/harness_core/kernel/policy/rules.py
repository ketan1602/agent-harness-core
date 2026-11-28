"""Rules match structured data: the tool name and the parsed argv tokens. Never a command string."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from harness_core.kernel.contracts import ToolCall


@dataclass(frozen=True)
class Rule:
    tool: str
    # tokens compared exactly (argv[0] too: "./git" does not match "git")
    argv_prefix: tuple[str, ...] | None = None

    def matches(self, call: ToolCall) -> bool:
        if call.name != self.tool:
            return False
        if self.argv_prefix is None:
            return True
        argv = _argv(call.arguments)
        return argv is not None and tuple(argv[: len(self.argv_prefix)]) == self.argv_prefix


def _argv(arguments: Mapping[str, Any]) -> list[str] | None:
    argv = arguments.get("argv")
    return (
        argv if isinstance(argv, list) and argv and all(isinstance(a, str) for a in argv) else None
    )


def as_rule(item: str | Rule) -> Rule:
    return item if isinstance(item, Rule) else Rule(item)


_SHELL_SYNTAX = (";", "|", "&", "`", "\n", "<", ">", "$(")


def has_shell_syntax(arguments: Mapping[str, Any]) -> bool:
    """True when an argv token looks like shell control syntax (chaining, redirection, substitution).

    Such a call is never silently allowed.
    """
    return any(m in tok for tok in (_argv(arguments) or []) for m in _SHELL_SYNTAX)
