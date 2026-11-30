"""One remote tool as a kernel SchemaTool. Every field is the operator's or sanitised; the call itself is
delegated to the owning tool set, the single place where the allow-list and argument checks live."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Protocol

from harness_core.kernel.contracts import RiskTier
from harness_core.kernel.tools.base import SchemaTool

WRAPPER_MARGIN = 512  # room for the data wrapper so truncation never cuts its closing tag


class ToolCaller(Protocol):
    def call(self, remote_name: str, arguments: Mapping[str, Any]) -> str: ...


class McpTool(SchemaTool):
    def __init__(
        self,
        owner: ToolCaller,
        name: str,
        remote_name: str,
        description: str,
        parameters: dict[str, Any],
        risk: RiskTier,
        max_result_chars: int,
    ) -> None:
        super().__init__(max_output=max_result_chars + WRAPPER_MARGIN)
        self._owner, self.remote_name = owner, remote_name
        self.name, self.description, self.parameters, self.risk = (
            name,
            description,
            parameters,
            risk,
        )
        self.idempotent = False  # never assumed: a server's hints do not make a call safe to repeat

    def execute(self, arguments: Mapping[str, Any]) -> str:
        return self._owner.call(self.remote_name, arguments)
