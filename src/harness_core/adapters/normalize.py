"""Harness-side repairs of a model's tool call, applied identically to every decision.

Two safe rules only. Neither ever turns one tool into another, and anything that does not match
strictly is left untouched, so the harness still judges (and may block) exactly what was meant.
"""
from __future__ import annotations

import inspect
import re
from collections.abc import Callable
from dataclasses import replace
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from harness_core.adapters.seam import Choice

PROVIDER_PREFIXES = ("functions.",)
NAMESPACE = "tool_name_namespace"
NUMERIC_STRING = "numeric_string"
_NUMBER = re.compile(r"^-?\d+(\.\d+)?$")


def _strip_namespace(name: str) -> str:
    for prefix in PROVIDER_PREFIXES:
        if name.startswith(prefix):
            return name[len(prefix):]
    return name


def _annotations(tools: list[Callable], name: str) -> dict:
    for tool in tools:
        if tool.__name__ == name:
            params = inspect.signature(tool, eval_str=True).parameters
            return {p: v.annotation for p, v in params.items()}
    return {}


def _number(value: object, annotation: object) -> int | float | None:
    if annotation not in (int, float) or not isinstance(value, str) or not _NUMBER.match(value):
        return None
    if annotation is float:
        return float(value)
    number = float(value)
    return int(number) if number == int(number) else None


def normalize_choice(choice: Choice, tools: list[Callable]) -> tuple[Choice, list[str]]:
    """The choice with provider namespace and numeric strings repaired, and the rules applied."""
    applied: list[str] = []
    tool = _strip_namespace(choice.tool)
    if tool != choice.tool:
        applied.append(NAMESPACE)
    types, arguments = _annotations(tools, tool), dict(choice.arguments)
    for key, value in choice.arguments.items():
        fixed = _number(value, types.get(key))
        if fixed is not None:
            arguments[key] = fixed
            applied.append(NUMERIC_STRING)
    if not applied:
        return choice, []
    return replace(choice, tool=tool, arguments=arguments), applied
