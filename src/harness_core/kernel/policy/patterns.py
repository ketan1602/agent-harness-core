"""Pattern rows: (id, category, regex[, view]) per surface, compiled into immutable tables.

A pattern's regex is searched against every string of the named view (the surface's default view
when none is given). Ids are stable identifiers; they are what a hit reports, never the text.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from harness_core.kernel.policy.surfaces import SURFACES

Row = tuple[str, ...]  # (id, category, regex) or (id, category, regex, view)
Table = dict[str, tuple["Pattern", ...]]


@dataclass(frozen=True)
class Pattern:
    id: str
    category: str
    rx: re.Pattern[str]
    view: str


def make_pattern(
    surface: str, id: str, category: str, regex: str, view: str | None = None, flags: int = 0
) -> Pattern:
    spec = SURFACES.get(surface)
    if spec is None:
        raise ValueError(f"unknown surface {surface!r}")
    view = view or spec.default_view
    if view not in spec.view_names:
        raise ValueError(f"unknown view {view!r} for surface {surface!r}")
    return Pattern(id, category, re.compile(regex, flags), view)


def compile_table(raw: Mapping[str, Sequence[Row]]) -> Table:
    return {
        surface: tuple(make_pattern(surface, *row) for row in rows) for surface, rows in raw.items()
    }
