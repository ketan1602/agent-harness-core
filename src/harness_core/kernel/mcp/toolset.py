"""McpToolSet: turns one MCP server's tools into kernel tools under a security model in which everything
the server says is untrusted. Risk tiers come only from the operator (default: ask every time, the
server's own hints are ignored), only allow-listed remote names are ever registered or callable, and
arguments are validated against the declared schema before anything is sent."""

from __future__ import annotations

import time
from collections.abc import Collection, Mapping
from typing import Any

from harness_core.kernel.contracts import RiskTier
from harness_core.kernel.loop.untrusted import tool_data
from harness_core.kernel.mcp.client import McpClient
from harness_core.kernel.mcp.errors import McpError
from harness_core.kernel.mcp.limits import McpLimits
from harness_core.kernel.mcp.names import check_server, valid_remote, wire_name
from harness_core.kernel.mcp.render import render_result
from harness_core.kernel.mcp.schema_clean import SchemaRejected, clean_schema, describe
from harness_core.kernel.mcp.tool import McpTool
from harness_core.kernel.tools.errors import ToolError
from harness_core.kernel.tools.registry import ToolRegistry
from harness_core.kernel.tools.schema import validate
from harness_core.logger import get_logger

log = get_logger(__name__)


class ToolNameCollision(ValueError):
    """Two allowed remote tools normalise to the same wire name."""


class McpToolSet:
    def __init__(
        self,
        client: McpClient,
        server: str,
        *,
        tiers: Mapping[str, RiskTier] | None = None,
        default_tier: RiskTier = RiskTier.IRREVERSIBLE_WRITE,
        allow: Collection[str] | None = None,
        max_result_chars: int = 20_000,
        call_timeout: float = 30.0,
        max_description_chars: int = 500,
        max_schema_chars: int = 8_000,
        max_tools: int = 200,
    ) -> None:
        self._client, self._server = client, check_server(server)
        self._tiers = {name: RiskTier(tier) for name, tier in (tiers or {}).items()}
        self._default = RiskTier(default_tier)
        self._allow = None if allow is None else frozenset(allow)
        self._limits = McpLimits(
            max_result_chars, call_timeout, max_description_chars, max_schema_chars, max_tools
        )
        self._by_remote: dict[str, McpTool] | None = None

    def tools(self) -> list[McpTool]:
        """The registered tools; the server is listed on first use and the answer is kept."""
        if self._by_remote is None:
            self.refresh()
        return list(self._by_remote.values())

    def refresh(self) -> None:
        loaded: dict[str, McpTool] = {}
        wires: set[str] = set()
        skipped = 0
        for index, entry in enumerate(self._client.list_tools()):
            name = entry.get("name")
            if not valid_remote(name):
                log.warning(
                    "mcp_tool_rejected", server=self._server, index=index, reason="bad name"
                )
                continue
            if self._allow is not None and name not in self._allow:
                skipped += 1
                continue
            tool = self._build(entry)
            if tool is None:
                continue
            if tool.name in wires:
                raise ToolNameCollision(f"two remote tools map to the tool name '{tool.name}'")
            if len(loaded) >= self._limits.max_tools:
                log.warning("mcp_tool_limit_reached", server=self._server, limit=len(loaded))
                break
            wires.add(tool.name)
            loaded[tool.remote_name] = tool
        self._by_remote = loaded
        log.info(
            "mcp_tools_loaded", server=self._server, registered=len(loaded), not_allowed=skipped
        )

    def _build(self, entry: Mapping[str, Any]) -> McpTool | None:
        remote = entry["name"]
        name = wire_name(self._server, remote)
        try:
            schema = clean_schema(
                entry.get("inputSchema"),
                max_chars=self._limits.max_schema_chars,
                max_description=self._limits.max_description_chars,
            )
        except SchemaRejected as exc:
            log.warning("mcp_tool_rejected", server=self._server, tool=name, reason=str(exc))
            return None
        description = describe(
            self._server, remote, entry.get("description"), self._limits.max_description_chars
        )
        risk = self._tiers.get(remote, self._default)  # annotations and hints are never consulted
        return McpTool(self, name, remote, description, schema, risk, self._limits.max_result_chars)

    def registry(self) -> ToolRegistry:
        return ToolRegistry(self.tools())

    def call(self, remote_name: str, arguments: Mapping[str, Any]) -> str:
        tool = (self._by_remote or {}).get(remote_name)
        if tool is None:
            raise ToolError("MCP tool is not available")  # not allow-listed or unknown: no I/O
        errors = validate(tool.parameters, dict(arguments))
        if errors:
            raise ToolError("invalid arguments: " + "; ".join(errors))
        started = time.monotonic()
        try:
            result = self._client.call_tool(
                remote_name, arguments, timeout=self._limits.call_timeout
            )
        except McpError as exc:
            log.warning("mcp_call_failed", server=self._server, tool=tool.name, code=exc.code)
            raise ToolError(tool_data(f"MCP error {exc.code}: {exc.message}", tool.name)) from None
        body = render_result(result, self._limits.max_result_chars, tool.name)
        failed = result.get("isError") is True
        log.info(
            "mcp_call",
            server=self._server,
            tool=tool.name,
            is_error=failed,
            size=len(body),
            duration_ms=int((time.monotonic() - started) * 1000),
        )
        if failed:
            raise ToolError(body)
        return body

    def close(self) -> None:
        self._client.close()
