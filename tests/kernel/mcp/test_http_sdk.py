"""Interoperability: the client against a real SDK server on 127.0.0.1 (streamable HTTP), for both reply
shapes (plain JSON and server-sent events)."""

import traceback

import httpx
import pytest

from harness_core.kernel.mcp import HttpTransport, McpClient, McpError, McpToolSet
from harness_core.kernel.mcp.errors import CODE_AUTH, CODE_TIMEOUT

TOKEN = "tok-9f8e7d6c5b4a39281706"
MODES = pytest.mark.parametrize("mode", ["json", "sse"])


@MODES
def test_handshake_list_and_call_over_both_reply_shapes(http_server, mode):
    server = http_server(mode)
    transport = HttpTransport(server.url, timeout=15)
    client = McpClient(transport)
    assert {"add", "echo"} <= {t["name"] for t in client.list_tools()}
    assert client.call_tool("add", {"a": 4, "b": 5})["content"][0]["text"] == "9"
    assert client.call_tool("boom", {}).get("isError") is True
    transport.close()


@MODES
def test_session_id_and_version_header_are_carried_and_session_is_deleted(http_server, mode):
    server = http_server(mode)
    transport = HttpTransport(server.url, timeout=15)
    client = McpClient(transport)
    client.list_tools()
    session = transport.session_id
    assert session
    transport.close()
    seen = server.requests()
    assert [r["method"] for r in seen][-1] == "DELETE" and seen[0]["session"] == ""
    assert all(r["session"] == session for r in seen[1:])
    assert all(r["version"] == client.protocol_version for r in seen[1:])
    gone = httpx.post(
        server.url,
        headers={"Mcp-Session-Id": session, "Accept": "application/json, text/event-stream"},
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
    )
    assert gone.status_code in (400, 404)  # the server no longer knows the session


@MODES
def test_bearer_is_sent_on_every_request_only_when_a_source_is_given(http_server, mode):
    secured = http_server(mode, token=TOKEN)
    transport = HttpTransport(secured.url, token_source=lambda: TOKEN, timeout=15)
    McpClient(transport).list_tools()
    transport.close()
    assert secured.requests() and all(r["auth_ok"] for r in secured.requests())
    open_server = http_server(mode)
    plain = HttpTransport(open_server.url, timeout=15)
    McpClient(plain).list_tools()
    plain.close()
    assert not any(r["auth"] for r in open_server.requests())


def test_token_never_appears_in_logs_or_exceptions(http_server, logs):
    server = http_server("sse", token=TOKEN)
    wrong = HttpTransport(server.url, token_source=lambda: TOKEN + "x", timeout=15)
    with pytest.raises(McpError) as caught:
        McpClient(wrong).initialize()
    assert caught.value.code == CODE_AUTH
    good = HttpTransport(server.url, token_source=lambda: TOKEN, timeout=15)
    McpToolSet(McpClient(good), "web", allow=["add"]).registry().get("web__add").run(
        {"a": 1, "b": 1}
    )
    good.close()
    rendered = "".join(traceback.format_exception(caught.value)) + repr(caught.value)
    assert TOKEN not in rendered and TOKEN not in str(logs) and logs


def test_missing_credential_is_an_auth_error_not_a_hang(http_server):
    server = http_server("json", token=TOKEN)
    with pytest.raises(McpError) as caught:
        McpClient(HttpTransport(server.url, timeout=15)).initialize()
    assert caught.value.code == CODE_AUTH


@MODES
def test_timeout_is_an_mcp_error_and_the_session_survives(http_server, mode):
    server = http_server(mode)
    transport = HttpTransport(server.url, timeout=15)
    client = McpClient(transport)
    client.initialize()
    with pytest.raises(McpError) as caught:
        client.call_tool("sleepy", {"seconds": 2}, timeout=0.4)
    assert caught.value.code == CODE_TIMEOUT
    assert client.call_tool("add", {"a": 1, "b": 2})["content"][0]["text"] == "3"
    transport.close()


def test_toolset_over_http_with_loop_tiers(http_server):
    server = http_server("sse")
    transport = HttpTransport(server.url, timeout=15)
    tools = McpToolSet(McpClient(transport), "web", tiers={"add": "read"}, allow=["add", "wipe"])
    by_name = {t.name: t.risk.value for t in tools.tools()}
    assert by_name == {"web__add": "read", "web__wipe": "irreversible_write"}
    transport.close()
