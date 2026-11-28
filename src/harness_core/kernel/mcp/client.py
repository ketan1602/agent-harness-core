"""McpClient: the initialize handshake with protocol-version negotiation, paginated tool listing under a
hard page limit, tool calls, and orderly close. Server replies are checked for shape; a violation is an
McpError, never a crash and never the raw payload."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Self

from harness_core.kernel.mcp.errors import CODE_PROTOCOL, McpError
from harness_core.kernel.mcp.text import clean_text
from harness_core.kernel.mcp.transport import LATEST_VERSION, SUPPORTED_VERSIONS, Transport


class McpClient:
    def __init__(
        self,
        transport: Transport,
        *,
        client_name: str = "harness-core",
        client_version: str = "2.0",
        max_pages: int = 20,
    ) -> None:
        if max_pages < 1:
            raise ValueError("McpClient needs max_pages >= 1")
        self._transport, self._max_pages = transport, max_pages
        self._info = {"name": client_name, "version": client_version}
        self.protocol_version: str | None = None
        self.server_name = ""

    def initialize(self) -> dict[str, Any]:
        """Negotiate a version, announce readiness. Any failure closes the transport first."""
        try:
            result = self._transport.request(
                "initialize",
                {"protocolVersion": LATEST_VERSION, "capabilities": {}, "clientInfo": self._info},
            )
            self._accept(result)
            self._transport.notify("notifications/initialized")
        except McpError:
            self.close()
            raise
        return result

    def _accept(self, result: Mapping[str, Any]) -> None:
        version = result.get("protocolVersion")
        if version not in SUPPORTED_VERSIONS:
            raise McpError(
                CODE_PROTOCOL, "the server speaks no protocol version this client supports"
            )
        if (
            not isinstance(result.get("capabilities"), dict)
            or "tools" not in result["capabilities"]
        ):
            raise McpError(CODE_PROTOCOL, "the server does not declare the tools capability")
        info = result.get("serverInfo")
        self.protocol_version = version
        self.server_name = clean_text(info.get("name") if isinstance(info, dict) else "", 64)

    def _ready(self) -> None:
        if self.protocol_version is None:
            self.initialize()

    def list_tools(self) -> list[dict[str, Any]]:
        """Every tool the server lists, following `nextCursor` for at most `max_pages` pages."""
        self._ready()
        tools: list[dict[str, Any]] = []
        cursor: str | None = None
        seen: set[str] = set()
        for _ in range(self._max_pages):
            page = self._transport.request("tools/list", {"cursor": cursor} if cursor else {})
            batch = page.get("tools")
            if not isinstance(batch, list) or not all(isinstance(t, dict) for t in batch):
                raise McpError(CODE_PROTOCOL, "tools/list returned a malformed page")
            tools.extend(batch)
            cursor = page.get("nextCursor")
            if not cursor:
                return tools
            if not isinstance(cursor, str) or cursor in seen:
                raise McpError(CODE_PROTOCOL, "tools/list returned an invalid or repeated cursor")
            seen.add(cursor)
        raise McpError(CODE_PROTOCOL, f"tools/list exceeded the page limit ({self._max_pages})")

    def call_tool(
        self, name: str, arguments: Mapping[str, Any], *, timeout: float | None = None
    ) -> dict[str, Any]:
        self._ready()
        params = {"name": name, "arguments": dict(arguments)}
        result = self._transport.request("tools/call", params, timeout=timeout)
        content = result.get("content", [])
        if not isinstance(content, list):
            raise McpError(CODE_PROTOCOL, "tools/call returned malformed content")
        return result

    def close(self) -> None:
        self._transport.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()
