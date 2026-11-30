"""Request headers and endpoint checks for the HTTP transport. The bearer credential is read here, per
request, and never leaves this module except inside the Authorization header."""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from urllib.parse import urlsplit

from harness_core.kernel.mcp.errors import CODE_AUTH, McpError
from harness_core.logger import get_logger

log = get_logger(__name__)
HEADER_VALUE = re.compile(r"^[\x21-\x7e]+$")
VERSION = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_RESERVED = {"authorization", "content-type", "accept", "mcp-session-id", "mcp-protocol-version"}
_LOOPBACK = {"localhost", "127.0.0.1", "::1"}


def check_endpoint(
    url: object, token_source: Callable[[], str] | None, headers: Mapping[str, str] | None
) -> None:
    """Loud errors for a missing url, a non-http url, a bearer over cleartext and reserved headers."""
    if not url or not isinstance(url, str):
        raise ValueError("HttpTransport requires the 'url' argument (no default exists)")
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError("HttpTransport 'url' must be an http(s) URL with a host")
    if token_source and parts.scheme != "https" and parts.hostname not in _LOOPBACK:
        raise ValueError("HttpTransport sends a bearer credential only over https")
    clash = sorted(k for k in (headers or {}) if k.lower() in _RESERVED)
    if clash:
        raise ValueError(f"HttpTransport 'headers' may not set {', '.join(clash)}")


def read_token(token_source: Callable[[], str] | None) -> str | None:
    """The current bearer credential, or None when no source was injected."""
    if token_source is None:
        return None
    try:
        token = token_source()
    except Exception as exc:  # noqa: BLE001 - the message may hold the secret: type only
        log.warning("mcp_http_token_source_failed", error_type=type(exc).__name__)
        raise McpError(CODE_AUTH, "the bearer credential source failed") from None
    if not isinstance(token, str) or not HEADER_VALUE.match(token):
        raise McpError(CODE_AUTH, "the bearer credential is empty or malformed")
    return token


def request_headers(
    extra: Mapping[str, str],
    token: str | None,
    session: str | None,
    version: str | None,
    *,
    with_content: bool,
) -> dict[str, str]:
    headers = dict(extra)
    headers["Accept"] = "application/json, text/event-stream"
    if with_content:
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if session:
        headers["Mcp-Session-Id"] = session
    if version:
        headers["MCP-Protocol-Version"] = version
    return headers
