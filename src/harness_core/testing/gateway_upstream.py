"""A local stand-in for the real upstream that reproduces its client allowlist: 401 unless the
User-Agent is the official OpenAI Python client's. Otherwise it answers like FakeEndpoint."""
from __future__ import annotations

import json
import threading
from http.server import ThreadingHTTPServer

from harness_core.testing.fake_endpoint import _Handler as _Fake
from harness_core.testing.fake_llm import plausible_model

ALLOWED = ("OpenAI/Python", "AsyncOpenAI/Python")


class _Handler(_Fake):
    def do_POST(self) -> None:
        agent = self.headers.get("User-Agent", "")
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length)
        self.server.seen.append({"headers": {k.title(): v for k, v in self.headers.items()}, "body": json.loads(raw or b"{}")})
        if not agent.startswith(ALLOWED):
            payload = json.dumps({"error": {"message": "unauthorized client", "type": "auth",
                                            "code": "upstream_401"}}).encode()
            self.send_response(401)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return
        original, self.rfile = self.rfile, _Replay(raw)
        try:
            super().do_POST()
        finally:
            self.rfile = original


class _Replay:
    def __init__(self, raw: bytes) -> None:
        self._raw = raw

    def read(self, _n: int = -1) -> bytes:
        return self._raw


class GatewayUpstream(ThreadingHTTPServer):
    def __init__(self) -> None:
        super().__init__(("127.0.0.1", 0), _Handler)
        self.requests: list[dict] = []
        self.seen: list[dict] = []
        self.respond = plausible_model
        self.total_tokens = 100
        threading.Thread(target=self.serve_forever, daemon=True).start()

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.server_address[1]}/v1"

    def close(self) -> None:
        self.shutdown()
        self.server_close()
