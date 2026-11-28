"""Scripted in-process replies for HttpTransport tests (no sockets)."""

import json

import httpx

from harness_core.kernel.mcp import HttpTransport

URL = "https://mcp.test/endpoint"
INIT = {"protocolVersion": "2025-03-26", "capabilities": {"tools": {}}, "serverInfo": {"name": "s"}}


def make(responder, **kw):
    seen = []

    def handler(request):
        seen.append(request)
        if request.method == "POST" and b'"id"' not in request.content:
            return httpx.Response(202)  # a notification: accepted, no body
        return responder(request, json.loads(request.content) if request.content else None)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    return HttpTransport(kw.pop("url", URL), client=client, **kw), seen


def rpc(body, result):
    return {"jsonrpc": "2.0", "id": body["id"], "result": result}


def as_json(body, result, **headers):
    return httpx.Response(200, json=rpc(body, result), headers=headers)


def as_sse(body, result, extra=b"", **headers):
    data = f"event: message\r\ndata: {json.dumps(rpc(body, result))}\r\n\r\n".encode()
    return httpx.Response(
        200, content=extra + data, headers={"content-type": "text/event-stream", **headers}
    )
