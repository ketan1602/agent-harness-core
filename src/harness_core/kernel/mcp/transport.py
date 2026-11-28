"""The transport seam of the MCP client: one small Protocol, plus the protocol versions it speaks."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Protocol

LATEST_VERSION = "2025-06-18"
SUPPORTED_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")


class Transport(Protocol):
    """Synchronous JSON-RPC 2.0 carrier. `request` returns the `result` object or raises McpError;
    `notify` sends a message that has no reply; `close` is idempotent and releases everything."""

    def request(
        self, method: str, params: Mapping[str, Any] | None = None, *, timeout: float | None = None
    ) -> dict[str, Any]: ...

    def notify(self, method: str, params: Mapping[str, Any] | None = None) -> None: ...

    def close(self) -> None: ...
