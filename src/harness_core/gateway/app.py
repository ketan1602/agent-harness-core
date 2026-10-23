"""The gateway's HTTP surface: /health and POST /v1/chat/completions, nothing else."""
from __future__ import annotations

import hmac
import json
import time
from collections.abc import AsyncIterator

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse

from harness_core.gateway.recorder import CallRecorder
from harness_core.gateway.upstream import Upstream, UpstreamResult, UpstreamUnreachable


def _error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"error": {"message": message, "type": "harness_gateway_error",
                                   "code": code}}, status_code=status)


def _code(body: dict) -> str | None:
    err = body.get("error") if isinstance(body, dict) else None
    return str(err.get("code")) if isinstance(err, dict) and err.get("code") is not None else "upstream_error"


def _wants_usage(body: dict) -> bool:
    return bool((body.get("stream_options") or {}).get("include_usage"))


def _sse(obj: dict | str) -> bytes:
    return f"data: {obj if isinstance(obj, str) else json.dumps(obj)}\n\n".encode()


def create_app(upstream: Upstream, recorder: CallRecorder, local_token: str) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    @app.get("/health")
    async def health() -> dict:
        return {"status": "ok"}

    async def stream_response(body: dict, started: float) -> JSONResponse | StreamingResponse:
        opened = await upstream.chat_stream({**body, "stream_options": {
            **(body.get("stream_options") or {}), "include_usage": True}})
        model, keep_usage = body.get("model"), _wants_usage(body)
        if opened.chunks is None:
            recorder.record(model=model, stream=True, status=opened.status, error=_code(opened.body),
                            latency=time.perf_counter() - started)
            return JSONResponse(opened.body, status_code=opened.status)
        return StreamingResponse(_relay(opened, model, keep_usage, started), media_type="text/event-stream")

    async def _relay(opened: UpstreamResult, model, keep_usage: bool, started: float) -> AsyncIterator[bytes]:
        usage, error = None, None
        try:
            async for chunk in opened.chunks:
                usage = chunk.get("usage") or usage
                if not chunk.get("choices") and not keep_usage:
                    continue
                yield _sse(chunk)
        except UpstreamUnreachable:
            error = "harness.upstream_unreachable"
            yield _sse({"error": {"message": "upstream stream failed", "code": error}})
        yield _sse("[DONE]")
        recorder.record(model=model, stream=True, status=200, usage=usage, error=error,
                        latency=time.perf_counter() - started)

    @app.post("/v1/chat/completions")
    async def chat(request: Request):
        sent = request.headers.get("authorization", "")
        if not hmac.compare_digest(sent.encode(), f"Bearer {local_token}".encode()):
            return _error(401, "harness.local_auth", "invalid local gateway token")
        body = await request.json()
        model = body.get("model")
        if recorder.at_cap():
            return _error(429, "harness.call_cap_exceeded", "call cap for this scope reached")
        started = time.perf_counter()
        try:
            if body.get("stream"):
                return await stream_response(body, started)
            result = await upstream.chat(body)
        except UpstreamUnreachable:
            recorder.record(model=model, stream=bool(body.get("stream")), status=502,
                            error="harness.upstream_unreachable", latency=time.perf_counter() - started)
            return _error(502, "harness.upstream_unreachable", "the upstream could not be reached")
        ok = result.status < 400
        recorder.record(model=model, stream=False, status=result.status,
                        usage=result.body.get("usage") if ok else None,
                        error=None if ok else _code(result.body), latency=time.perf_counter() - started)
        return JSONResponse(result.body, status_code=result.status)

    return app
