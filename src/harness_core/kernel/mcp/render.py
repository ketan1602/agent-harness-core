"""Turning an MCP tool result into the text the model may see: text parts are kept, binary parts are
replaced by a note, the whole is scrubbed, truncated and wrapped as data, never as instructions."""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from typing import Any

from harness_core.kernel.loop.untrusted import tool_data
from harness_core.kernel.mcp.text import clean_text
from harness_core.kernel.scrub import scrub_text
from harness_core.kernel.textutil import truncate

MAX_PARTS = 100


def _text(item: Mapping[str, Any], cap: int) -> str:
    return item["text"][:cap] if isinstance(item.get("text"), str) else ""


def _binary(item: Mapping[str, Any], cap: int) -> str:
    return f"[{clean_text(item.get('type'), 16)} content omitted ({clean_text(item.get('mimeType'), 64)})]"


def _resource(item: Mapping[str, Any], cap: int) -> str:
    inner = item.get("resource")
    if isinstance(inner, dict) and isinstance(inner.get("text"), str):
        return inner["text"][:cap]
    uri = clean_text(inner.get("uri") if isinstance(inner, dict) else "", 200)
    return f"[binary resource omitted: {uri}]"


def _link(item: Mapping[str, Any], cap: int) -> str:
    return f"[resource link: {clean_text(item.get('uri'), 200)}]"


_PARTS: dict[str, Callable[[Mapping[str, Any], int], str]] = {
    "text": _text,
    "image": _binary,
    "audio": _binary,
    "resource": _resource,
    "resource_link": _link,
}


def _unsupported(item: Mapping[str, Any], cap: int) -> str:
    return "[unsupported content omitted]"


def _part(item: Mapping[str, Any]) -> Callable[[Mapping[str, Any], int], str]:
    kind = item.get("type")
    return _PARTS.get(kind, _unsupported) if isinstance(kind, str) else _unsupported


def render_result(result: Mapping[str, Any], limit: int, call_id: str) -> str:
    """The wrapped, scrubbed, bounded text of a result. `call_id` must be charset-safe."""
    cap = limit * 2
    content = result.get("content")
    items = [
        i for i in (content if isinstance(content, list) else [])[:MAX_PARTS] if isinstance(i, dict)
    ]
    parts = [_part(item)(item, cap) for item in items]
    raw = "\n".join(p for p in parts if p)
    structured = result.get("structuredContent")
    if not raw and isinstance(structured, dict):
        raw = json.dumps(structured, default=str)
    body = truncate(scrub_text(raw[:cap]), limit)
    return tool_data(body, call_id)
