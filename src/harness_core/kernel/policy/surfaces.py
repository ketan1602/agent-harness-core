"""Surfaces: where a call's text lives. Each surface maps a call to named views of normalised text.

A tool declares its surface with a class attribute `surface` ("shell" or "sql"). The tool name is
always scanned. Without a tool (a policy sees only the call) the surface is inferred from the
argument shape: `argv` means shell, `sql` means sql. A tool that declares none is not scanned.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from harness_core.kernel.policy.shellnorm import shell_views
from harness_core.kernel.policy.sqlnorm import sql_views

Views = Callable[[str, Mapping[str, Any]], dict[str, list[str]]]
_CAMEL = re.compile(r"(?<=[a-z0-9])(?=[A-Z])")
_NAME_SPLIT = re.compile(r"[./:]|__")
_INFER = {"argv": "shell", "sql": "sql"}


def name_views(name: str, _arguments: Mapping[str, Any]) -> dict[str, list[str]]:
    """Case, `-`/`_`, camelCase and namespace prefixes (`functions.x`, `mcp__srv__x`) normalised."""
    flat = _CAMEL.sub("_", unicodedata.normalize("NFKC", name)).lower()
    flat = re.sub(r"[-\s]+", "_", flat)
    return {"name": [re.sub(r"_+", "_", flat), re.sub(r"_+", "_", _NAME_SPLIT.split(flat)[-1])]}


@dataclass(frozen=True)
class Surface:
    views: Views
    default_view: str
    view_names: frozenset[str]


SURFACES: dict[str, Surface] = {
    "shell": Surface(shell_views, "cmd", frozenset({"cmd", "pipe", "raw"})),
    "sql": Surface(sql_views, "stmt", frozenset({"stmt", "text"})),
    "tool_name": Surface(name_views, "name", frozenset({"name"})),
}


def surfaces_for(arguments: Mapping[str, Any], tool: Any | None) -> tuple[str, ...]:
    """Always the tool name; plus the declared surface, or an inferred one when no tool is given."""
    if tool is not None:
        declared = getattr(tool, "surface", None)
        return ("tool_name",) if declared is None else ("tool_name", _known(declared, tool))
    inferred = next((s for key, s in _INFER.items() if key in arguments), None)
    return ("tool_name",) if inferred is None else ("tool_name", inferred)


def _known(surface: str, tool: Any) -> str:
    if surface not in SURFACES or surface == "tool_name":
        raise ValueError(
            f"tool {getattr(tool, 'name', '?')!r} declares unknown surface {surface!r}"
        )
    return surface
