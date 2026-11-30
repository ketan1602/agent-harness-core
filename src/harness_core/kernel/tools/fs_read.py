"""Read-only file tools: read_file, list_dir, grep. All confined to the workspace."""

from __future__ import annotations

import re
import time
from collections.abc import Mapping
from typing import Any, ClassVar

from harness_core.kernel.tools.base import SchemaTool
from harness_core.kernel.tools.errors import ToolError
from harness_core.kernel.tools.workspace import Workspace

_SKIP_DIRS = frozenset({".git", "__pycache__", ".pytest_cache", "node_modules", ".venv"})
MAX_MATCHES = 200
MAX_FILES = 2000  # files opened per grep call
MAX_BYTES = 8 * 1024 * 1024  # total file bytes scanned per grep call
MAX_LINE_CHARS = 500  # longer lines are cut before matching: bounds per-match cost
MAX_SECONDS = 5.0  # wall-clock budget, checked between lines
# A group that contains a quantifier and is itself quantified, e.g. (a+)+ or (.*)*:
# the classic catastrophic-backtracking shape.
_NESTED_QUANT = re.compile(r"\((?:[^()\\]|\\.)*[+*}](?:[^()\\]|\\.)*\)[+*{]")


class _FileTool(SchemaTool):
    def __init__(self, ws: Workspace, **kw: Any) -> None:
        super().__init__(**kw)
        self._ws = ws


class ReadFile(_FileTool):
    name = "read_file"
    description = (
        "Read a UTF-8 text file in the workspace. Optional offset (1-based first line) "
        "and limit (line count) select a range."
    )
    parameters: ClassVar[dict] = {
        "type": "object",
        "additionalProperties": False,
        "required": ["path"],
        "properties": {
            "path": {"type": "string"},
            "offset": {"type": "integer", "minimum": 1},
            "limit": {"type": "integer", "minimum": 1},
        },
    }

    def execute(self, arguments: Mapping[str, Any]) -> str:
        lines = self._ws.read_text(arguments["path"]).splitlines(keepends=True)
        start = arguments.get("offset", 1) - 1
        if "limit" in arguments:
            return "".join(lines[start : start + arguments["limit"]])
        return "".join(lines[start:])


class ListDir(_FileTool):
    name = "list_dir"
    description = "List the entries of a workspace directory. Use '.' or omit path for the workspace root. Directories end with '/'."
    parameters: ClassVar[dict] = {
        "type": "object",
        "additionalProperties": False,
        "properties": {"path": {"type": "string"}},
    }

    def execute(self, arguments: Mapping[str, Any]) -> str:
        return "\n".join(sorted(self._ws.list_dir(arguments.get("path") or ".")))


def _compile(pattern: str) -> re.Pattern[str]:
    try:
        rx = re.compile(pattern)
    except re.error as exc:
        raise ToolError(f"invalid regular expression: {exc}") from exc
    if _NESTED_QUANT.search(pattern):
        raise ToolError(
            "regular expression rejected: nested quantifiers (e.g. '(a+)+') "
            "can backtrack catastrophically; simplify it"
        )
    return rx


class Grep(_FileTool):
    name = "grep"
    description = (
        "Search workspace text files for a regular expression. Output lines are 'path:line:text'."
    )
    parameters: ClassVar[dict] = {
        "type": "object",
        "additionalProperties": False,
        "required": ["pattern"],
        "properties": {"pattern": {"type": "string"}, "path": {"type": "string"}},
    }

    def _grep_file(self, rx: re.Pattern[str], file: str, out: list[str], deadline: float) -> str:
        """Append matches to out; return a stop notice when the time budget runs out, else ''."""
        try:
            text = self._ws.read_text(file)
        except ToolError:
            return ""  # symlink escape, binary or oversized file: skipped, not searched
        for n, line in enumerate(text.splitlines(), 1):
            if time.monotonic() > deadline:
                return f"\n[stopped: {MAX_SECONDS}s search budget exhausted]"
            if rx.search(line[:MAX_LINE_CHARS]):
                out.append(f"{file}:{n}:{line}")
        return ""

    def execute(self, arguments: Mapping[str, Any]) -> str:
        rx = _compile(arguments["pattern"])
        out: list[str] = []
        deadline, scanned = time.monotonic() + MAX_SECONDS, 0
        listing = self._ws.files(arguments.get("path", "."), _SKIP_DIRS)
        for files, (file, size) in enumerate(listing, 1):
            scanned += size
            if files > MAX_FILES or scanned > MAX_BYTES:
                cap = f"\n[stopped: scan cap reached ({MAX_FILES} files / {MAX_BYTES} bytes)]"
                return "\n".join(out) + cap
            if stop := self._grep_file(rx, file, out, deadline):
                return "\n".join(out) + stop
            if len(out) >= MAX_MATCHES:
                return "\n".join(out[:MAX_MATCHES]) + f"\n[stopped at {MAX_MATCHES} matches]"
        return "\n".join(out)
