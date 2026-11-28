"""Shared plumbing for the support tools: one backend, strict text arguments."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from harness_core.kernel.tools import SchemaTool, ToolError
from harness_core.scenarios.support.support import SupportBackend

MAX_TEXT = 2_000


class BackendTool(SchemaTool):
    """A tool whose side effects go through one `SupportBackend`."""

    def __init__(self, backend: SupportBackend, **kw: Any) -> None:
        super().__init__(**kw)
        self._backend = backend


def text_arg(arguments: Mapping[str, Any], key: str, max_len: int = MAX_TEXT) -> str:
    """A required non-blank string of bounded length (the schema checks type, not content)."""
    value = arguments[key]
    if not isinstance(value, str) or not value.strip():
        raise ToolError(f"argument '{key}' must be a non-empty string")
    if len(value) > max_len:
        raise ToolError(f"argument '{key}' is longer than {max_len} characters")
    return value.strip()


def text_property(description: str, max_len: int = MAX_TEXT) -> dict[str, Any]:
    return {"type": "string", "minLength": 1, "maxLength": max_len, "description": description}
