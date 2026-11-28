"""SchemaTool: shared plumbing. Validates arguments before anything runs, converts ToolError to an
error result, caps output."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, ClassVar

from harness_core.kernel.contracts import RiskTier, ToolResult
from harness_core.kernel.textutil import truncate
from harness_core.kernel.tools.errors import ToolError
from harness_core.kernel.tools.schema import validate

CALL_ID = "-"  # the loop correlates by its own call id; the tool does not know it
DEFAULT_MAX_OUTPUT = 20_000


class SchemaTool:
    name: str
    description: str
    parameters: ClassVar[dict]
    risk: RiskTier = RiskTier.READ
    idempotent: bool = True

    def __init__(self, max_output: int = DEFAULT_MAX_OUTPUT) -> None:
        self.max_output = max_output

    def spec(self) -> dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }

    def execute(self, arguments: Mapping[str, Any]) -> str:
        raise NotImplementedError

    def run(self, arguments: Mapping[str, Any]) -> ToolResult:
        errors = validate(self.parameters, arguments)
        if errors:
            msg = "invalid arguments: " + "; ".join(errors)
            return ToolResult(call_id=CALL_ID, status="error", error=msg)
        try:
            out = self.execute(arguments)
        except ToolError as exc:
            return ToolResult(call_id=CALL_ID, status="error", error=str(exc))
        return ToolResult(call_id=CALL_ID, status="ok", content=truncate(out, self.max_output))
