"""Deferred tool loading: above a threshold only `search_tools` plus the always-on tools are listed;
searching activates matches for the run. Activation widens what is listed and callable, never what
policy permits: only tools the `allowed` predicate accepts can be found or activated, and every call
still goes through the executor's policy. Use one DeferredRegistry per run (activation state lives
here)."""

from __future__ import annotations

import json
import os
from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass
from typing import Any, ClassVar

from harness_core.kernel.protocols import ToolRegistry
from harness_core.kernel.tools.base import SchemaTool
from harness_core.kernel.tools.errors import ToolError

SEARCH_TOOL = "search_tools"
MAX_RESULTS = 5
ENV_MAX_TOOLS = "HARNESS_DEFER_MAX_TOOLS"
ENV_MAX_SCHEMA_CHARS = "HARNESS_DEFER_MAX_SCHEMA_CHARS"


@dataclass(frozen=True)
class DeferralConfig:
    max_tools: int = 20
    max_schema_chars: int = 20_000

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> DeferralConfig:
        e = os.environ if env is None else env
        try:
            cfg = cls(
                int(e.get(ENV_MAX_TOOLS, cls.max_tools)),
                int(e.get(ENV_MAX_SCHEMA_CHARS, cls.max_schema_chars)),
            )
        except ValueError as exc:
            raise ValueError(
                f"{ENV_MAX_TOOLS} and {ENV_MAX_SCHEMA_CHARS} must be integers"
            ) from exc
        if cfg.max_tools < 1 or cfg.max_schema_chars < 1:
            raise ValueError(f"{ENV_MAX_TOOLS} and {ENV_MAX_SCHEMA_CHARS} must be >= 1")
        return cfg


def _fn(spec: Mapping[str, Any]) -> Mapping[str, Any]:
    return spec.get("function", spec)


def _name(spec: Mapping[str, Any]) -> str:
    return _fn(spec)["name"]


class SearchTools(SchemaTool):
    name = SEARCH_TOOL
    description = (
        "Search the tools that are not listed yet by keyword. Matching tools are returned "
        "with their specs and become available for this run."
    )
    parameters: ClassVar[dict] = {
        "type": "object",
        "additionalProperties": False,
        "required": ["query"],
        "properties": {"query": {"type": "string"}},
    }

    def __init__(self, owner: DeferredRegistry, **kw: Any) -> None:
        super().__init__(**kw)
        self._owner = owner

    def execute(self, arguments: Mapping[str, Any]) -> str:
        terms = arguments["query"].lower().split()
        if not terms:
            raise ToolError("query must not be empty")
        return json.dumps(self._owner.activate_matching(terms))


class DeferredRegistry:
    def __init__(
        self,
        inner: ToolRegistry,
        *,
        allowed: Callable[[str], bool],
        always_on: Collection[str] = (),
        config: DeferralConfig | None = None,
    ) -> None:
        self._inner, self._allowed = inner, allowed
        self._always, self._cfg = frozenset(always_on), config or DeferralConfig()
        self._active: dict[str, Mapping[str, Any]] = {}
        self._search = SearchTools(self)

    def _all(self) -> list[Mapping[str, Any]]:
        return list(self._inner.specs())

    def deferring(self) -> bool:
        specs = self._all()
        return (
            len(specs) > self._cfg.max_tools or len(json.dumps(specs)) > self._cfg.max_schema_chars
        )

    def specs(self) -> list[Mapping[str, Any]]:
        if not self.deferring():
            return self._all()
        listed = [s for s in self._all() if _name(s) in self._always or _name(s) in self._active]
        return [self._search.spec(), *listed]

    def get(self, name: str):
        if name == SEARCH_TOOL:
            return self._search if self.deferring() else None
        if self.deferring() and name not in self._always and name not in self._active:
            return None  # deferred and not activated: indistinguishable from an unknown tool
        return self._inner.get(name)

    def activate_matching(self, terms: list[str]) -> list[Mapping[str, Any]]:
        scored = []
        for spec in self._all():
            name = _name(spec)
            if name in self._always or not self._allowed(name):
                continue
            text = f"{name} {_fn(spec).get('description', '')}".lower()
            if score := sum(t in text for t in terms):
                scored.append((-score, name, spec))
        hits = [spec for _, _, spec in sorted(scored, key=lambda x: x[:2])[:MAX_RESULTS]]
        self._active.update({_name(s): s for s in hits})
        return hits

    def reset(self) -> None:
        self._active.clear()
