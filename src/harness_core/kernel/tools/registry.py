"""ToolRegistry implementation. specs() returns function definitions in the shape providers expect
(and the shape the provider's argument repair relies on)."""

from __future__ import annotations

from collections.abc import Iterable

from harness_core.kernel.tools.base import SchemaTool


class ToolRegistry:
    def __init__(self, tools: Iterable[SchemaTool] = ()) -> None:
        self._tools: dict[str, SchemaTool] = {}
        for tool in tools:
            self.register(tool)

    def register(self, tool: SchemaTool) -> None:
        if tool.name in self._tools:
            raise ValueError(f"duplicate tool name '{tool.name}'")
        if not tool.description or tool.parameters.get("type") != "object":
            raise ValueError(
                f"tool '{tool.name}' needs a description and an object parameter schema"
            )
        self._tools[tool.name] = tool

    def get(self, name: str) -> SchemaTool | None:
        return self._tools.get(name)

    def specs(self) -> list[dict]:
        return [t.spec() for t in self._tools.values()]
