"""Stdio transport: a child process speaking newline-delimited JSON-RPC 2.0 on stdin and stdout. A reader
thread feeds a bounded queue (back-pressure, never unbounded growth) and one line is capped in size. The
child gets a scrubbed environment and its own process group; it is terminated on close and on any
transport or protocol failure, so no orphan is left."""

from __future__ import annotations

import itertools
import json
import queue
import threading
import time
from collections.abc import Mapping, Sequence
from typing import Any

from harness_core.kernel.mcp import jsonrpc
from harness_core.kernel.mcp.errors import (
    CODE_CLOSED,
    CODE_PROTOCOL,
    CODE_TIMEOUT,
    CODE_TRANSPORT,
    McpError,
)
from harness_core.kernel.mcp.procutil import spawn, terminate
from harness_core.logger import get_logger

log = get_logger(__name__)
_POLL = 0.1


class StdioTransport:
    def __init__(
        self,
        command: str,
        args: Sequence[str] = (),
        env: Mapping[str, str] | None = None,
        cwd: str | None = None,
        timeout: float = 30.0,
        max_line_bytes: int = 4 * 1024 * 1024,
        queue_size: int = 256,
    ) -> None:
        if timeout <= 0 or max_line_bytes < 1024 or queue_size < 1:
            raise ValueError(
                "StdioTransport needs timeout > 0, max_line_bytes >= 1024, queue_size >= 1"
            )
        self._timeout, self._max_line = timeout, max_line_bytes
        try:
            self._proc = spawn(command, args, env, cwd)
        except OSError as exc:
            log.warning("mcp_stdio_spawn_failed", error_type=type(exc).__name__)
            raise McpError(CODE_TRANSPORT, "could not start the server process") from None
        self._inbox: queue.Queue[dict[str, Any]] = queue.Queue(maxsize=queue_size)
        self._eof, self._closed, self._violation = threading.Event(), False, ""
        self._lock, self._ids = threading.Lock(), itertools.count(1)
        self._reader = threading.Thread(target=self._read_loop, name="mcp-stdio", daemon=True)
        self._reader.start()

    @property
    def pid(self) -> int:
        return self._proc.pid

    def _read_loop(self) -> None:
        out, skipped = self._proc.stdout, 0
        try:
            while not self._closed:
                line = out.readline(self._max_line + 1)
                if not line:
                    break
                if len(line) > self._max_line and not line.endswith(b"\n"):
                    self._violation = "server output line exceeds the size limit"
                    break
                message = jsonrpc.decode_line(line)
                if message is None:
                    skipped += 1
                    if skipped == 1:
                        log.warning("mcp_stdio_non_json_line", size=len(line))
                    continue
                self._offer(message)
        except (OSError, ValueError) as exc:
            log.warning("mcp_stdio_read_failed", error_type=type(exc).__name__)
        finally:
            out.close()
            self._eof.set()

    def _offer(self, message: dict[str, Any]) -> None:
        while not self._closed:
            try:
                self._inbox.put(message, timeout=_POLL)
                return
            except queue.Full:
                continue

    def _send(self, body: dict[str, Any]) -> None:
        data = json.dumps(body, separators=(",", ":")).encode() + b"\n"
        try:
            self._proc.stdin.write(data)
            self._proc.stdin.flush()
        except (OSError, ValueError):
            self._shutdown()
            raise McpError(CODE_CLOSED, "server process is not accepting input") from None

    def _next(self, deadline: float) -> dict[str, Any]:
        while True:
            ended = self._eof.is_set()  # read before the queue: every put precedes the flag
            try:
                return self._inbox.get(timeout=_POLL)
            except queue.Empty:
                pass
            if ended:
                self._shutdown()
                code = CODE_PROTOCOL if self._violation else CODE_CLOSED
                raise McpError(code, self._violation or "server process ended")
            if time.monotonic() >= deadline:
                raise McpError(CODE_TIMEOUT, "request timed out")

    def request(
        self, method: str, params: Mapping[str, Any] | None = None, *, timeout: float | None = None
    ) -> dict[str, Any]:
        with self._lock:
            self._require_open()
            rid = next(self._ids)
            self._send(jsonrpc.request_body(rid, method, params))
            deadline = time.monotonic() + (timeout or self._timeout)
            try:
                return self._await_reply(rid, deadline)
            except McpError as exc:
                if exc.code == CODE_TIMEOUT and not self._closed:
                    self._cancel(rid)
                raise

    def _await_reply(self, rid: int, deadline: float) -> dict[str, Any]:
        while True:
            message = self._next(deadline)
            if jsonrpc.is_reply(message, rid):
                return jsonrpc.result_of(message)
            if jsonrpc.is_server_request(message):
                self._send(jsonrpc.unsupported_reply(message))

    def _cancel(self, rid: int) -> None:
        body = jsonrpc.notification_body("notifications/cancelled", {"requestId": rid})
        try:
            self._send(body)
        except McpError:
            log.warning("mcp_stdio_cancel_failed")

    def notify(self, method: str, params: Mapping[str, Any] | None = None) -> None:
        with self._lock:
            self._require_open()
            self._send(jsonrpc.notification_body(method, params))

    def _require_open(self) -> None:
        if self._closed:
            raise McpError(CODE_CLOSED, "transport is closed")

    def _shutdown(self) -> None:
        self._closed = True
        terminate(self._proc)

    def close(self) -> None:
        if not self._closed:
            self._shutdown()
        self._reader.join(timeout=2.0)
