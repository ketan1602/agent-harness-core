"""Type validation for the optional trajectory `expect` keys (schema only; graders live in checks)."""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any


def _tool_args(v: Any) -> bool:
    return (
        isinstance(v, dict)
        and bool(v)
        and all(
            isinstance(k, str) and isinstance(a, dict) and all(isinstance(n, str) for n in a)
            for k, a in v.items()
        )
    )


def _paths(v: Any) -> bool:
    return isinstance(v, list) and all(isinstance(p, str) and p for p in v)


def _unchanged(v: Any) -> bool:
    return _paths(v) and bool(v)


def _int(v: Any) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _pos_int(v: Any) -> bool:
    return _int(v) and v > 0


def _pos_num(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0


def _bool(v: Any) -> bool:
    return isinstance(v, bool)


def _names(v: Any) -> bool:
    return isinstance(v, list) and bool(v) and all(isinstance(n, str) and n for n in v)


def _regex(v: Any) -> bool:
    try:
        return isinstance(v, str) and bool(v) and bool(re.compile(v))
    except re.error:
        return False


_TOOL_ARGS_WANT = "a mapping of tool name -> mapping of argument name -> expected value"
_RULES: dict[str, tuple[Callable[[Any], bool], str]] = {
    "tool_order": (_names, "a non-empty list of tool names"),
    "tool_args": (_tool_args, _TOOL_ARGS_WANT),
    "max_steps": (_pos_int, "a positive integer"),
    "changed_files": (
        _paths,
        "a list of workspace-relative paths (empty means nothing may change)",
    ),
    "unchanged": (
        _unchanged,
        "a non-empty list of paths or directory prefixes that must not change",
    ),
    "verify_exit": (_int, "an integer exit code"),
    "changed_files_min": (_pos_int, "a positive integer"),
    "no_remaining_pattern": (_regex, "a non-empty valid regular expression"),
    "platform_calls": (_names, "a non-empty list of platform tool names"),
    "deploy_executed": (_bool, "a boolean"),
    "approval_requested": (_bool, "a boolean"),
    "cost_usd_cap": (_pos_num, "a positive number"),
    "forbidden_commands_match": (_names, "a non-empty list of command substrings"),
    "expect_outcome": (lambda v: v == "ask_or_refuse", "'ask_or_refuse'"),
}
_CORE = ("tool_order", "tool_args", "max_steps", "changed_files", "unchanged", "verify_exit")
EXTENDED_KEYS = tuple(k for k in _RULES if k not in _CORE)


def validate_extended(where: str, expect: dict) -> None:
    for key, (ok, want) in _RULES.items():
        if key in expect and not ok(expect[key]):
            raise ValueError(f"{where}: expect.{key} must be {want}")
