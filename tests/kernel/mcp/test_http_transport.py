"""HttpTransport behaviour against scripted in-process replies (no sockets): reply shapes, session and
version headers, credential handling and every refusal."""

import json

import httpx
import pytest

from harness_core.kernel.mcp import HttpTransport, McpClient, McpError
from harness_core.kernel.mcp.errors import CODE_AUTH, CODE_PROTOCOL, CODE_TRANSPORT
from harness_core.kernel.mcp.sse import iter_data

from .http_support import INIT, URL, as_json, as_sse, make


def test_url_is_required_and_has_no_default():
    with pytest.raises(TypeError, match="url"):
        HttpTransport()
    for bad in ("", None, "ftp://x/y", "https://"):
        with pytest.raises(ValueError, match="url"):
            HttpTransport(bad)


def test_bearer_over_cleartext_non_loopback_and_reserved_headers_are_refused():
    with pytest.raises(ValueError, match="https"):
        HttpTransport("http://mcp.test/x", token_source=lambda: "t")
    HttpTransport("http://127.0.0.1:1/x", token_source=lambda: "t").close()
    with pytest.raises(ValueError, match="Authorization"):
        HttpTransport(URL, headers={"Authorization": "Bearer static"})


def test_json_and_sse_replies_are_both_read_and_headers_follow_the_session():
    def respond(request, body):
        if body["method"] == "initialize":
            return as_json(body, INIT, **{"Mcp-Session-Id": "sess-1"})
        return as_sse(body, {"tools": []}, extra=b": keep-alive\n\nevent: ping\ndata: {}\n\n")

    transport, seen = make(respond)
    client = McpClient(transport)
    assert client.list_tools() == []
    assert transport.session_id == "sess-1"
    later = seen[1:]
    assert all(r.headers["mcp-session-id"] == "sess-1" for r in later)
    assert all(r.headers["mcp-protocol-version"] == "2025-03-26" for r in later)
    assert "mcp-protocol-version" not in seen[0].headers
    assert "application/json" in seen[0].headers["accept"]


def test_close_deletes_only_a_session_the_server_issued():
    methods = []

    def respond(request, body):
        methods.append(request.method)
        if request.method == "DELETE":
            return httpx.Response(405)  # the server keeps sessions; tolerated
        return as_json(body, INIT, **{"Mcp-Session-Id": "s2"})

    transport, _ = make(respond)
    McpClient(transport).initialize()
    transport.close()
    assert methods == ["POST", "DELETE"]  # the initialize reply, then the session delete
    bare, seen = make(lambda r, b: as_json(b, INIT))
    McpClient(bare).initialize()
    bare.close()
    assert "DELETE" not in [r.method for r in seen]


def test_sse_event_split_across_chunks_and_unrelated_messages_are_handled():
    assert list(
        iter_data(["data: a", "data: b", "", ": c", "event: x", "data: no", "", "data:z"])
    ) == [
        "a\nb",
        "z",
    ]

    def respond(request, body):
        other = json.dumps({"jsonrpc": "2.0", "id": 99, "result": {}})
        return as_sse(body, INIT, extra=f"data: {other}\n\ndata: not json\n\n".encode())

    transport, _ = make(respond)
    assert McpClient(transport).initialize()["protocolVersion"] == "2025-03-26"


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(200, content=b"not json", headers={"content-type": "application/json"}),
        httpx.Response(200, content=b"<html>", headers={"content-type": "text/html"}),
        httpx.Response(200, content=b"", headers={"content-type": "text/event-stream"}),
        httpx.Response(200, json=[{"jsonrpc": "2.0", "id": 77, "result": {}}]),
        httpx.Response(200, json={"jsonrpc": "2.0", "id": 1, "result": [1]}),
    ],
)
def test_malformed_replies_are_protocol_errors(response):
    transport, _ = make(lambda r, b: response)
    with pytest.raises(McpError) as caught:
        transport.request("initialize")
    assert caught.value.code == CODE_PROTOCOL


def test_oversize_reply_is_refused_while_reading():
    big = httpx.Response(200, content=b"x" * 5000, headers={"content-type": "application/json"})
    transport, _ = make(lambda r, b: big, max_response_bytes=2048)
    with pytest.raises(McpError, match="size limit"):
        transport.request("tools/list")


def test_jsonrpc_error_keeps_the_code_and_drops_the_payload():
    error = {
        "jsonrpc": "2.0",
        "id": 1,
        "error": {
            "code": -32602,
            "message": "bad token=sk-SECRET123456 " + "E" * 999,
            "data": {"stack": "S"},
        },
    }
    transport, _ = make(lambda r, b: httpx.Response(200, json=error))
    with pytest.raises(McpError) as caught:
        transport.request("tools/call")
    assert caught.value.code == -32602 and len(caught.value.message) <= 200
    assert "SECRET" not in str(caught.value) and "stack" not in str(caught.value)


def test_http_failures_map_to_codes_without_the_body():
    statuses = {401: CODE_AUTH, 403: CODE_AUTH, 500: CODE_TRANSPORT, 404: CODE_TRANSPORT}
    for status, code in statuses.items():
        transport, _ = make(lambda r, b, s=status: httpx.Response(s, text="secret=hunter2hunter2"))
        with pytest.raises(McpError) as caught:
            transport.request("initialize")
        assert caught.value.code == code and "hunter2" not in str(caught.value)


def test_expired_session_is_reported():
    def respond(request, body):
        if body["method"] == "initialize":
            return as_json(body, INIT, **{"Mcp-Session-Id": "gone"})
        return httpx.Response(404)

    transport, _ = make(respond)
    transport.request("initialize")
    with pytest.raises(McpError, match="expired"):
        transport.request("tools/list")
