"""Shared matching engine for the hardline and dangerous lists. A hit carries an id and a category
only: never the matched text and never the arguments."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from harness_core.kernel.contracts import ToolCall
from harness_core.kernel.policy.patterns import Pattern, Table
from harness_core.kernel.policy.surfaces import SURFACES, surfaces_for


@dataclass(frozen=True)
class Hit:
    rule_id: str
    category: str


class Matcher:
    """Scans the tool name, and the arguments when the tool declares a surface."""

    hit_type: type[Hit] = Hit

    def __init__(self, table: Table) -> None:
        self._table = table

    def _first(self, surface: str, call: ToolCall) -> Pattern | None:
        views = SURFACES[surface].views(call.name, call.arguments)
        return next(
            (p for p in self._table.get(surface, ()) if any(p.rx.search(t) for t in views[p.view])),
            None,
        )

    def _check(self, call: ToolCall, tool: Any | None) -> Hit | None:
        for surface in surfaces_for(call.arguments, tool):
            pattern = self._first(surface, call)
            if pattern is not None:
                return self.hit_type(pattern.id, pattern.category)
        return None
