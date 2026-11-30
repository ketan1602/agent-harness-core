"""A caller-supplied x-trace-id travels on every request, so a service's request log joins the run's trace."""

import json

import httpx

from harness_core.kernel.mcp import HttpTransport


def test_trace_id_header_is_sent_on_every_request():
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        seen.append(request.headers.get("x-trace-id"))
        if "id" not in body:
            return httpx.Response(202)
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": body["id"], "result": {}})

    transport = HttpTransport("http://svc/mcp", headers={"x-trace-id": "tr1"}, client=httpx.Client(transport=httpx.MockTransport(handler)))
    transport.request("initialize", {})
    transport.notify("notifications/initialized")
    transport.request("tools/list", {})
    assert seen == ["tr1", "tr1", "tr1"]
