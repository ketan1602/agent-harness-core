"""JSON-RPC 2.0 message building and reply checking shared by every transport."""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

from harness_core.kernel.mcp.errors import CODE_PROTOCOL, McpError
from harness_core.kernel.mcp.text import clean_text

MAX_ERROR_CHARS = 200
METHOD_NOT_FOUND = -32601


def request_body(rid: int, method: str, params: Mapping[str, Any] | None) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": rid, "method": method, "params": dict(params or {})}


def notification_body(method: str, params: Mapping[str, Any] | None) -> dict[str, Any]:
    body: dict[str, Any] = {"jsonrpc": "2.0", "method": method}
    if params:
        body["params"] = dict(params)
    return body


def is_reply(message: Any, rid: int) -> bool:
    """True for a response (result or error, no method) carrying exactly this integer id."""
    return (
        isinstance(message, dict)
        and type(message.get("id")) is int
        and message["id"] == rid
        and "method" not in message
        and ("result" in message or "error" in message)
    )


def is_server_request(message: Any) -> bool:
    return isinstance(message, dict) and "method" in message and "id" in message


def unsupported_reply(message: Mapping[str, Any]) -> dict[str, Any]:
    """The refusal sent for a request the server makes to us: this client offers no capabilities."""
    error = {"code": METHOD_NOT_FOUND, "message": "method not supported by this client"}
    return {"jsonrpc": "2.0", "id": message["id"], "error": error}


def result_of(reply: Mapping[str, Any]) -> dict[str, Any]:
    """The `result` object of a reply, or McpError with the server's code and a cleaned short message."""
    if "error" in reply:
        err = reply["error"]
        code = err.get("code") if isinstance(err, dict) else None
        text = err.get("message") if isinstance(err, dict) else None
        raise McpError(
            code if type(code) is int else CODE_PROTOCOL,
            clean_text(text, MAX_ERROR_CHARS) or "server error",
        )
    result = reply.get("result")
    if not isinstance(result, dict):
        raise McpError(CODE_PROTOCOL, "reply result is not an object")
    return result


def decode_line(line: bytes) -> dict[str, Any] | None:
    """One line of a stream as a JSON object, or None when it is not one."""
    try:
        message = json.loads(line)
    except ValueError:
        return None
    return message if isinstance(message, dict) else None
