"""The one error type of the MCP client. It carries a numeric code and a short, cleaned message and
never the server's raw payload."""

from __future__ import annotations

CODE_TIMEOUT = -32001
CODE_TRANSPORT = -32002
CODE_PROTOCOL = -32003
CODE_CLOSED = -32004
CODE_AUTH = -32005


class McpError(Exception):
    """A JSON-RPC error from the server (its code is kept) or a client-side transport or protocol failure
    (one of the CODE_* constants above)."""

    def __init__(self, code: int, message: str) -> None:
        super().__init__(f"MCP error {code}: {message}")
        self.code = code
        self.message = message
