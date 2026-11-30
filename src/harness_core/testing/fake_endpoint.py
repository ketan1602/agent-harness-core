"""A local OpenAI-compatible chat server for tests, so frameworks make real HTTP calls to nothing real.

Every framework speaks HTTP to LLM_BASE_URL, so this is the one stand-in that works for all of
them. It answers with the plausible model from fake_llm: as a tool call when the request offers
tools, otherwise as plain JSON content.
"""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from harness_core.testing.fake_llm import plausible_model


def _completion(reply: str, with_tools: bool, tokens: int) -> dict:
    message: dict = {"role": "assistant", "content": reply}
    try:
        decision = json.loads(reply)
    except ValueError:
        decision = None
    if with_tools and isinstance(decision, dict) and "tool" in decision:
        call = {"id": "call_1", "type": "function", "function": {
            "name": decision["tool"], "arguments": json.dumps(decision["arguments"])}}
        message = {"role": "assistant", "content": None, "tool_calls": [call]}
    return {"id": "chatcmpl-test", "object": "chat.completion", "created": 0, "model": "test",
            "choices": [{"index": 0, "message": message,
                         "finish_reason": "tool_calls" if "tool_calls" in message else "stop"}],
            "usage": {"prompt_tokens": tokens // 2, "completion_tokens": tokens - tokens // 2,
                      "total_tokens": tokens}}


def _stream(completion: dict) -> str:
    """The same completion as server-sent events, the way a streaming client asks for it."""
    choice = completion["choices"][0]
    delta = dict(choice["message"])
    for index, call in enumerate(delta.get("tool_calls", [])):
        call["index"] = index
    base = {"id": completion["id"], "object": "chat.completion.chunk", "created": 0, "model": "test"}
    chunks = [{**base, "choices": [{"index": 0, "delta": delta, "finish_reason": None}]},
              {**base, "choices": [{"index": 0, "delta": {}, "finish_reason": choice["finish_reason"]}]},
              {**base, "choices": [], "usage": completion["usage"]}]
    return "".join(f"data: {json.dumps(c)}\n\n" for c in chunks) + "data: [DONE]\n\n"


def _text(content) -> str:
    """Message content is a string, or a list of typed parts (as Strands sends it)."""
    if isinstance(content, list):
        return "".join(part.get("text", "") for part in content)
    return content


class _Handler(BaseHTTPRequestHandler):
    def do_POST(self) -> None:
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.requests.append(body)
        user = _text(next(m["content"] for m in reversed(body["messages"]) if m["role"] == "user"))
        answered = any(m["role"] == "tool" for m in body["messages"])
        reply = "Recorded." if answered else self.server.respond(user)
        completion = _completion(reply, bool(body.get("tools")), self.server.total_tokens)
        streaming = bool(body.get("stream"))
        payload = (_stream(completion) if streaming else json.dumps(completion)).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream" if streaming else "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, *args) -> None:
        return


class FakeEndpoint(ThreadingHTTPServer):
    def __init__(self) -> None:
        super().__init__(("127.0.0.1", 0), _Handler)
        self.requests: list[dict] = []
        self.respond = plausible_model
        self.total_tokens = 100
        threading.Thread(target=self.serve_forever, daemon=True).start()

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.server_address[1]}/v1"
