"""Lint rule registry: a rule is a function Profile -> list[str] messages, registered under its id.
A new rule is a new entry."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from harness_core.kernel.profile_spec.profile import Profile

RULES: dict[str, Callable[[Profile], list[str]]] = {}


@dataclass(frozen=True)
class Violation:
    rule: str
    message: str


def rule(rule_id: str):
    def deco(fn: Callable[[Profile], list[str]]):
        if rule_id in RULES:
            raise ValueError(f"duplicate lint rule: {rule_id}")
        RULES[rule_id] = fn
        return fn

    return deco
