"""Translate the loop's internal message history to the OpenAI wire format.

Internal tool calls are flat ({id, name, arguments: dict}) and tool messages carry `is_error`;
the wire wants {id, type: "function", function: {name, arguments: <JSON string>}} and only
{role, tool_call_id, content} on tool messages. Pure, idempotent, and never mutates its input.
An unknown role raises ValueError naming the role (never the content): sending a guessed shape
fails opaquely at the endpoint, so the boundary fails loudly instead.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping, Sequence
from typing import Any


def _arguments(raw: Any) -> str:
    if isinstance(raw, str):
        return raw
    return json.dumps(raw if raw is not None else {}, sort_keys=True)


def _wire_call(call: Mapping[str, Any]) -> dict[str, Any]:
    fn = call.get("function")
    source = fn if isinstance(fn, Mapping) else call
    return {
        "id": str(call.get("id", "")),
        "type": "function",
        "function": {
            "name": str(source.get("name", "")),
            "arguments": _arguments(source.get("arguments")),
        },
    }


def _plain(message: Mapping[str, Any]) -> dict[str, Any]:
    out = {"role": message["role"], "content": message.get("content")}
    if "name" in message:
        out["name"] = message["name"]
    return out


def _assistant(message: Mapping[str, Any]) -> dict[str, Any]:
    calls = [_wire_call(c) for c in message.get("tool_calls") or []]
    content = message.get("content")
    if not calls:
        return {"role": "assistant", "content": content}
    return {"role": "assistant", "content": content or None, "tool_calls": calls}


def _tool(message: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "role": "tool",
        "tool_call_id": message.get("tool_call_id"),
        "content": message.get("content"),
    }


_BY_ROLE: dict[str, Callable[[Mapping[str, Any]], dict[str, Any]]] = {
    "system": _plain,
    "developer": _plain,
    "user": _plain,
    "assistant": _assistant,
    "tool": _tool,
}


def to_wire(messages: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for message in messages:
        convert = _BY_ROLE.get(str(message.get("role")))
        if convert is None:
            raise ValueError(f"unknown message role: {message.get('role')!r}")
        out.append(convert(message))
    return out
