"""A local gateway on 127.0.0.1 that answers only when the bearer token is one it expects, and
records every Authorization header it sees. `reply(request_body) -> dict` builds the success body."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def chat_reply(body):
    message = {"role": "assistant", "content": "hi"}
    return {
        "choices": [{"message": message, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 1, "completion_tokens": 1},
    }


def rpc_reply(body):
    return {"jsonrpc": "2.0", "id": body["id"], "result": {}}


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        app, auth = self.server.app, self.headers.get("Authorization", "")
        app.seen.append(auth)
        ok = auth.startswith("Bearer ") and auth[7:] in app.expected
        reply = app.reply(json.loads(raw or b"{}")) if ok else {"error": {}}
        data = json.dumps(reply).encode()
        self.send_response(200 if ok else 401)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


class Gateway:
    def __init__(self, expected_tokens, reply=chat_reply):
        self.expected, self.seen, self.reply = list(expected_tokens), [], reply
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self.httpd.daemon_threads = True
        self.httpd.app = self
        self.thread = threading.Thread(
            target=self.httpd.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True
        )

    @property
    def base(self):
        return f"http://127.0.0.1:{self.httpd.server_address[1]}"

    def start(self):
        self.thread.start()
        return self

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()
