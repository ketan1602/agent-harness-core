"""Run the gateway on a loopback ephemeral port in a background thread."""
from __future__ import annotations

import secrets
import socket
import threading
import time
from typing import Self

import uvicorn

from harness_core.gateway.app import create_app
from harness_core.gateway.recorder import CallRecorder
from harness_core.gateway.upstream import Upstream


class GatewayServer:
    def __init__(self, upstream_base_url: str, upstream_api_key: str,
                 max_calls_per_scope: int | None = None, timeout: float = 120.0) -> None:
        self.upstream = Upstream(upstream_base_url, upstream_api_key, timeout)
        self.recorder = CallRecorder(max_calls_per_scope)
        self.token = secrets.token_urlsafe(32)
        self._sock = socket.socket()
        self._sock.bind(("127.0.0.1", 0))
        self.base_url = f"http://127.0.0.1:{self._sock.getsockname()[1]}/v1"
        config = uvicorn.Config(create_app(self.upstream, self.recorder, self.token), log_level="critical")
        self._server = uvicorn.Server(config)
        self._thread = threading.Thread(target=self._server.run, kwargs={"sockets": [self._sock]}, daemon=True)

    def __enter__(self) -> Self:
        self._thread.start()
        deadline = time.monotonic() + 10
        while not self._server.started and time.monotonic() < deadline:
            time.sleep(0.01)
        if not self._server.started:
            raise RuntimeError("gateway did not start")
        return self

    def __exit__(self, *exc) -> None:
        self._server.should_exit = True
        self._thread.join(timeout=10)
        self._sock.close()
