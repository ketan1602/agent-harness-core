"""The hardline blocklist: calls refused outright, whatever any rule, approval, policy, wrapper,
profile or environment variable says. Nothing here has an off switch.

`HARNESS_HARDLINE_EXTRA` may name a JSON file of extra patterns, a list of objects with `surface`,
`id` and `regex` (optional `view`, `category`). It can only add rules: ids are prefixed `extra.` so
they can never shadow a built-in, and the built-in table is always present. A malformed file is a
loud error naming the variable. There is no default path.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from typing import Any

from harness_core.kernel.contracts import ToolCall
from harness_core.kernel.policy.hardline_data import HARDLINE_ROWS
from harness_core.kernel.policy.matcher import Hit, Matcher
from harness_core.kernel.policy.patterns import Pattern, Table, compile_table, make_pattern

EXTRA_ENV = "HARNESS_HARDLINE_EXTRA"
_ID = re.compile(r"^[a-z0-9][a-z0-9_.-]{0,63}$")
_BUILTIN: Table = compile_table(HARDLINE_ROWS)


@dataclass(frozen=True)
class HardlineHit(Hit):
    """Stable rule_id and a category. Never the matched text or the arguments."""


class HardlineConfigError(ValueError):
    """The extra-patterns file named by HARNESS_HARDLINE_EXTRA is unusable."""


def _fail(reason: str) -> HardlineConfigError:
    return HardlineConfigError(f"{EXTRA_ENV}: {reason}")


def _extra_pattern(index: int, entry: Any) -> tuple[str, Pattern]:
    if not isinstance(entry, dict) or not {"surface", "id", "regex"} <= entry.keys():
        raise _fail(f"entry {index} must be an object with surface, id and regex")
    surface, ident, regex = entry["surface"], entry["id"], entry["regex"]
    if not all(isinstance(v, str) for v in (surface, ident, regex)) or not _ID.match(ident):
        raise _fail(f"entry {index} has a non-string field or an invalid id")
    category = entry.get("category", "custom")
    try:
        return surface, make_pattern(
            surface, f"extra.{ident}", category, regex, entry.get("view"), re.IGNORECASE
        )
    except (ValueError, re.error) as exc:
        raise _fail(f"entry {index} is invalid ({type(exc).__name__})") from None


def _load_extra(path: str) -> list[tuple[str, Pattern]]:
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError) as exc:
        raise _fail(f"cannot read a JSON list of patterns ({type(exc).__name__})") from None
    if not isinstance(data, list):
        raise _fail("the file must contain a JSON list")
    return [_extra_pattern(i, e) for i, e in enumerate(data)]


def _merged(extra: list[tuple[str, Pattern]]) -> Table:
    table = dict(_BUILTIN)
    for surface, pattern in extra:
        table[surface] = (*table.get(surface, ()), pattern)
    return table


class Hardline(Matcher):
    hit_type = HardlineHit

    def __init__(self) -> None:
        path = os.environ.get(EXTRA_ENV)
        super().__init__(_merged(_load_extra(path)) if path else _BUILTIN)

    def check(self, call: ToolCall, tool: Any | None = None) -> HardlineHit | None:
        hit = self._check(call, tool)
        return hit if isinstance(hit, HardlineHit) else None
