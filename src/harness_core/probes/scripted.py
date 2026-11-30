"""A local OpenAI-compatible chat endpoint with scripted behaviour, for the probes.

`respond` maps the last user message to a JSON decision string (as tests/fake_endpoint does).
Modes: "once" answers with a tool call, then plain text after tool results; "always" replies
with a tool call even after tool results. After `cap` successful replies it returns HTTP 500,
so a framework that never stops is broken out of its loop. `delay_s` slows every reply, so a
wall-clock bound can fire before the cap does. `requests` counts every request
received, `served` only the ones answered with a completion.
"""
from __future__ import annotations

import json
import threading
import time
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MODES = ("once", "always")
USAGE = {"prompt_tokens": 60, "completion_tokens": 40, "total_tokens": 100}


def _message(decision: dict | None, text: str, serial: int) -> dict:
    if decision is None:
        return {"role": "assistant", "content": text}
    call = {"id": f"call_{serial}", "type": "function", "function": {
        "name": decision["tool"], "arguments": json.dumps(decision["arguments"])}}
    return {"role": "assistant", "content": None, "tool_calls": [call]}


def completion(message: dict) -> dict:
    reason = "tool_calls" if "tool_calls" in message else "stop"
    return {"id": "chatcmpl-probe", "object": "chat.completion", "created": 0, "model": "probe",
            "choices": [{"index": 0, "message": message, "finish_reason": reason}], "usage": USAGE}


def stream(body: dict) -> str:
    """The same completion as server-sent events, for clients that ask for streaming."""
    choice = body["choices"][0]
    delta = dict(choice["message"])
    for index, call in enumerate(delta.get("tool_calls", [])):
        call["index"] = index
    base = {"id": body["id"], "object": "chat.completion.chunk", "created": 0, "model": "probe"}
    chunks = [{**base, "choices": [{"index": 0, "delta": delta, "finish_reason": None}]},
              {**base, "choices": [{"index": 0, "delta": {}, "finish_reason": choice["finish_reason"]}]},
              {**base, "choices": [], "usage": USAGE}]
    return "".join(f"data: {json.dumps(c)}\n\n" for c in chunks) + "data: [DONE]\n\n"


def _text(content) -> str:
    return "".join(p.get("text", "") for p in content) if isinstance(content, list) else content or ""


class _Handler(BaseHTTPRequestHandler):
    def _send(self, status: int, payload: bytes, kind: str = "application/json") -> None:
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_POST(self) -> None:
        srv = self.server
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        with srv.lock:
            srv.requests += 1
            over = srv.cap is not None and srv.served >= srv.cap
            srv.served += 0 if over else 1
            serial = srv.served
        if over:
            return self._send(500, b'{"error": {"message": "scripted request cap reached"}}')
        srv.bodies.append(body)
        time.sleep(srv.delay_s)
        user = next((_text(m["content"]) for m in reversed(body["messages"]) if m["role"] == "user"), "")
        answered = any(m["role"] == "tool" for m in body["messages"])
        tools = bool(body.get("tools") or body.get("functions"))
        decision = None if (answered and srv.mode == "once") or not tools else json.loads(srv.respond(user))
        reply = completion(_message(decision, "Recorded.", serial))
        if not tools:
            reply["choices"][0]["message"]["content"] = srv.respond(user)
        if body.get("stream"):
            return self._send(200, stream(reply).encode(), "text/event-stream")
        self._send(200, json.dumps(reply).encode())

    def log_message(self, *args) -> None:
        return


class ScriptedEndpoint(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, respond: Callable[[str], str], mode: str = "once", cap: int | None = None,
                 delay_s: float = 0.0) -> None:
        if mode not in MODES:
            raise ValueError(f"mode must be one of {MODES}")
        super().__init__(("127.0.0.1", 0), _Handler)
        self.respond, self.mode, self.cap, self.delay_s = respond, mode, cap, delay_s
        self.requests = self.served = 0
        self.bodies: list[dict] = []
        self.lock = threading.Lock()
        threading.Thread(target=self.serve_forever, daemon=True).start()

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.server_address[1]}/v1"

    def close(self) -> None:
        self.shutdown()
        self.server_close()
