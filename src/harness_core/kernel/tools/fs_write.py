"""Write tools: write_file (create or replace) and edit_file (exact, unique match).
Risk tier REVERSIBLE_WRITE; the policy decides whether they run."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, ClassVar

from harness_core.kernel.contracts import RiskTier
from harness_core.kernel.tools.base import SchemaTool
from harness_core.kernel.tools.errors import ToolError
from harness_core.kernel.tools.workspace import Workspace


class _WriteTool(SchemaTool):
    risk = RiskTier.REVERSIBLE_WRITE

    def __init__(self, ws: Workspace, **kw: Any) -> None:
        super().__init__(**kw)
        self._ws = ws

    def _store(self, rel: str, text: str) -> None:
        self._ws.write_text(rel, text)


class WriteFile(_WriteTool):
    name = "write_file"
    description = "Create or fully replace a text file in the workspace."
    idempotent = True
    parameters: ClassVar[dict] = {
        "type": "object",
        "additionalProperties": False,
        "required": ["path", "content"],
        "properties": {"path": {"type": "string"}, "content": {"type": "string"}},
    }

    def execute(self, arguments: Mapping[str, Any]) -> str:
        self._store(arguments["path"], arguments["content"])
        return f"wrote {arguments['path']}"


class EditFile(_WriteTool):
    name = "edit_file"
    description = (
        "Replace one exact occurrence of old_string with new_string in a file. "
        "Fails unless old_string matches exactly once."
    )
    idempotent = False  # a second identical edit no longer matches
    parameters: ClassVar[dict] = {
        "type": "object",
        "additionalProperties": False,
        "required": ["path", "old_string", "new_string"],
        "properties": {
            "path": {"type": "string"},
            "old_string": {"type": "string"},
            "new_string": {"type": "string"},
        },
    }

    def execute(self, arguments: Mapping[str, Any]) -> str:
        text, old = self._ws.read_text(arguments["path"]), arguments["old_string"]
        if not old:
            raise ToolError("old_string must not be empty")
        count = text.count(old)
        if count != 1:
            raise ToolError(
                "old_string not found"
                if count == 0
                else f"old_string matches {count} places; add context to make it unique"
            )
        self._store(arguments["path"], text.replace(old, arguments["new_string"], 1))
        return f"edited {arguments['path']}"
