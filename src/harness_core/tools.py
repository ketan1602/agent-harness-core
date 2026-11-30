from __future__ import annotations

import inspect
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from harness_core.authority import AuthorityViolationError, DecisionAuthority, authority_guard
from harness_core.logger import get_logger

logger = get_logger(__name__)


@dataclass
class ToolSpec:
    name: str
    fn: Callable
    requires: DecisionAuthority = DecisionAuthority.DECIDE_WITHIN_SCOPE
    description: str = ""


class ToolRegistry:
    """Policy gate between model suggestions and tool execution.

    MODEL SUGGESTS → ToolRegistry.dispatch() CHECKS → TOOL EXECUTES

    The registry enforces two orthogonal constraints:
      - allowed_tools: which tools this agent instance may use (scope boundary). None allows
        every registered tool; a list allows exactly those, so an empty list allows none.
      - requires authority: minimum DecisionAuthority to run a given tool.

    Agent nodes receive the registry via LangGraph config:
        registry = config["configurable"]["tool_registry"]
        result = await registry.dispatch("web_search", authority, query="...")
    """

    def __init__(self, allowed_tools: list[str] | None = None) -> None:
        self._tools: dict[str, ToolSpec] = {}
        self._allowed: set[str] | None = None if allowed_tools is None else set(allowed_tools)

    def register(
        self,
        name: str,
        requires: DecisionAuthority = DecisionAuthority.DECIDE_WITHIN_SCOPE,
        description: str = "",
    ) -> Callable:
        def decorator(fn: Callable) -> Callable:
            self._tools[name] = ToolSpec(name=name, fn=fn, requires=requires,
                                          description=description)
            return fn
        return decorator

    def check(self, name: str, authority: DecisionAuthority, /, **kwargs: Any) -> dict:
        """Authorise and validate a call without executing it.

        Returns {"allowed": bool, "reason": str}; reasons are unknown_tool, tool_not_allowed,
        authority and invalid_arguments, followed by a detail.
        """
        spec = self._tools.get(name)
        if spec is None:
            return {"allowed": False, "reason": f"unknown_tool:{name}"}
        if self._allowed is not None and name not in self._allowed:
            return {"allowed": False, "reason": f"tool_not_allowed:{name}"}
        try:
            authority_guard(authority, spec.requires, name)
        except AuthorityViolationError as exc:
            return {"allowed": False, "reason": f"authority:{exc}"}
        try:
            inspect.signature(spec.fn).bind(**kwargs)
        except TypeError as exc:
            return {"allowed": False, "reason": f"invalid_arguments:{exc}"}
        return {"allowed": True, "reason": "allowed"}

    async def dispatch(
        self, name: str, authority: DecisionAuthority, /, **kwargs: Any
    ) -> Any:
        if name not in self._tools:
            raise KeyError(f"Tool '{name}' not registered in ToolRegistry")
        if self._allowed is not None and name not in self._allowed:
            raise PermissionError(
                f"Tool '{name}' not in allowed_tools for this agent — "
                f"add it to HarnessConfig.allowed_tools"
            )
        spec = self._tools[name]
        authority_guard(authority, spec.requires, name)
        result = (
            await spec.fn(**kwargs)
            if inspect.iscoroutinefunction(spec.fn)
            else spec.fn(**kwargs)
        )
        logger.info("tool_dispatched", tool=name, authority=authority.value)
        return result

    def list_tools(self) -> list[dict]:
        return [
            {"name": s.name, "requires": s.requires.value, "description": s.description}
            for s in self._tools.values()
        ]
