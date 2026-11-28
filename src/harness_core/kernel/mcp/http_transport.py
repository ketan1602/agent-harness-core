"""Streamable-HTTP transport: every JSON-RPC message is a POST; the reply is plain JSON or a server-sent
event stream and both are handled. The server's `Mcp-Session-Id` is carried on every later request and
released with a DELETE on close. The bearer credential comes only from the injected `token_source`, is
read per request, and is never logged or placed in an exception. There is no default URL."""

from __future__ import annotations

import itertools
import json
import threading
import time
from collections.abc import Callable, Mapping
from typing import Any

import httpx

from harness_core.kernel.mcp import jsonrpc
from harness_core.kernel.mcp.errors import (
    CODE_AUTH,
    CODE_CLOSED,
    CODE_TIMEOUT,
    CODE_TRANSPORT,
    McpError,
)
from harness_core.kernel.mcp.http_headers import (
    HEADER_VALUE,
    VERSION,
    check_endpoint,
    read_token,
    request_headers,
)
from harness_core.kernel.mcp.http_reply import read_reply
from harness_core.logger import get_logger

log = get_logger(__name__)


class HttpTransport:
    def __init__(
        self,
        url: str,
        token_source: Callable[[], str] | None = None,
        headers: Mapping[str, str] | None = None,
        timeout: float = 30.0,
        max_response_bytes: int = 8 * 1024 * 1024,
        client: httpx.Client | None = None,
    ) -> None:
        if timeout <= 0 or max_response_bytes < 1024:
            raise ValueError("HttpTransport needs timeout > 0 and max_response_bytes >= 1024")
        check_endpoint(url, token_source, headers)
        self._url, self._token_source = url, token_source
        self._headers, self._timeout = dict(headers or {}), timeout
        self._max_bytes, self._owns_client = max_response_bytes, client is None
        self._client = client or httpx.Client(timeout=timeout)
        self._lock, self._ids = threading.Lock(), itertools.count(1)
        self._session: str | None = None
        self._version: str | None = None
        self._closed = False

    @property
    def session_id(self) -> str | None:
        return self._session

    def _request_headers(self, *, with_content: bool = True) -> dict[str, str]:
        return request_headers(
            self._headers,
            read_token(self._token_source),
            self._session,
            self._version,
            with_content=with_content,
        )

    def _post(self, body: dict[str, Any], timeout: float) -> httpx.Response:
        if self._closed:
            raise McpError(CODE_CLOSED, "transport is closed")
        try:
            request = self._client.build_request(
                "POST",
                self._url,
                content=json.dumps(body, separators=(",", ":")),
                headers=self._request_headers(),
                timeout=timeout,
            )
            return self._client.send(request, stream=True)
        except httpx.TimeoutException:
            raise McpError(CODE_TIMEOUT, "request timed out") from None
        except httpx.HTTPError as exc:
            log.warning("mcp_http_failed", error_type=type(exc).__name__)
            raise McpError(
                CODE_TRANSPORT, f"http transport failure ({type(exc).__name__})"
            ) from None

    def _check_status(self, response: httpx.Response) -> None:
        status = response.status_code
        if status < 400:
            return
        response.close()
        code = CODE_AUTH if status in (401, 403) else CODE_TRANSPORT
        if status == 404 and self._session:
            raise McpError(CODE_TRANSPORT, "http 404: the server session has expired")
        raise McpError(code, f"http status {status}")

    def request(
        self, method: str, params: Mapping[str, Any] | None = None, *, timeout: float | None = None
    ) -> dict[str, Any]:
        limit = timeout or self._timeout
        with self._lock:
            rid = next(self._ids)
            response = self._post(jsonrpc.request_body(rid, method, params), limit)
            try:
                self._check_status(response)
                if method == "initialize":
                    self._take_session(response)
                reply = read_reply(response, rid, time.monotonic() + limit, self._max_bytes)
            except httpx.TimeoutException:
                raise McpError(CODE_TIMEOUT, "request timed out") from None
            except httpx.HTTPError as exc:
                raise McpError(
                    CODE_TRANSPORT, f"http read failure ({type(exc).__name__})"
                ) from None
            finally:
                response.close()
            result = jsonrpc.result_of(reply)
            if method == "initialize":
                self._take_version(result)
            return result

    def _take_session(self, response: httpx.Response) -> None:
        session = response.headers.get("mcp-session-id")
        if session and HEADER_VALUE.match(session):
            self._session = session

    def _take_version(self, result: Mapping[str, Any]) -> None:
        version = result.get("protocolVersion")
        if isinstance(version, str) and VERSION.match(version):
            self._version = version

    def notify(self, method: str, params: Mapping[str, Any] | None = None) -> None:
        with self._lock:
            response = self._post(jsonrpc.notification_body(method, params), self._timeout)
            try:
                self._check_status(response)
            finally:
                response.close()

    def close(self) -> None:
        if self._closed:
            return
        try:
            if self._session:
                self._delete_session()
        finally:
            self._closed = True
            if self._owns_client:
                self._client.close()

    def _delete_session(self) -> None:
        try:
            response = self._client.delete(
                self._url, headers=self._request_headers(with_content=False), timeout=self._timeout
            )
        except (httpx.HTTPError, McpError) as exc:
            log.warning("mcp_http_session_delete_failed", error_type=type(exc).__name__)
            return
        if response.status_code >= 400 and response.status_code != 405:
            log.warning("mcp_http_session_delete_refused", status=response.status_code)
