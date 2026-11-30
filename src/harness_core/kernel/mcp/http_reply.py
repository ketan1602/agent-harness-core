"""Reading the reply to one POST: plain JSON or a server-sent event stream, bounded in bytes and time."""

from __future__ import annotations

import codecs
import json
import time
from collections.abc import Iterator
from typing import Any

import httpx

from harness_core.kernel.mcp import jsonrpc, sse
from harness_core.kernel.mcp.errors import CODE_PROTOCOL, CODE_TIMEOUT, McpError


def _chunks(response: httpx.Response, deadline: float, max_bytes: int) -> Iterator[bytes]:
    total = 0
    for chunk in response.iter_bytes():
        total += len(chunk)
        if total > max_bytes:
            raise McpError(CODE_PROTOCOL, "response exceeds the size limit")
        if time.monotonic() > deadline:
            raise McpError(CODE_TIMEOUT, "request timed out")
        yield chunk


def _lines(chunks: Iterator[bytes]) -> Iterator[str]:
    decoder, pending = codecs.getincrementaldecoder("utf-8")(errors="replace"), ""
    for chunk in chunks:
        pending += decoder.decode(chunk)
        *lines, pending = pending.split("\n")
        for line in lines:
            yield line.rstrip("\r")
    yield pending.rstrip("\r")


def _from_events(chunks: Iterator[bytes], rid: int) -> dict[str, Any]:
    for payload in sse.iter_data(_lines(chunks)):
        try:
            message = json.loads(payload)
        except ValueError:
            continue  # an event that is not JSON cannot be our reply
        if jsonrpc.is_reply(message, rid):
            return message
    raise McpError(CODE_PROTOCOL, "the event stream ended without a reply")


def _from_json(chunks: Iterator[bytes], rid: int) -> dict[str, Any]:
    try:
        body = json.loads(b"".join(chunks))
    except ValueError:
        raise McpError(CODE_PROTOCOL, "response is not valid JSON") from None
    for message in body if isinstance(body, list) else [body]:
        if jsonrpc.is_reply(message, rid):
            return message
    raise McpError(CODE_PROTOCOL, "the response carries no reply to the request")


def read_reply(
    response: httpx.Response, rid: int, deadline: float, max_bytes: int
) -> dict[str, Any]:
    """The reply message for request `rid`; other messages in a stream are ignored."""
    kind = response.headers.get("content-type", "").split(";")[0].strip().lower()
    chunks = _chunks(response, deadline, max_bytes)
    if kind == "text/event-stream":
        return _from_events(chunks, rid)
    if kind == "application/json":
        return _from_json(chunks, rid)
    raise McpError(CODE_PROTOCOL, "unexpected response content type")
