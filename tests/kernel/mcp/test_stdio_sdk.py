"""Interoperability: the client against a real SDK server run as a stdio child process."""

import time

import pytest

from harness_core.kernel.mcp import (
    SUPPORTED_VERSIONS,
    McpClient,
    McpError,
    McpToolSet,
    StdioTransport,
)
from harness_core.kernel.mcp.errors import CODE_CLOSED, CODE_TIMEOUT
from harness_core.kernel.tools import ToolError

from .conftest import pid_alive


@pytest.fixture
def client(stdio_args):
    transport = StdioTransport(**stdio_args, timeout=15)
    yield McpClient(transport)
    transport.close()


def test_handshake_negotiates_a_version_and_names_the_server(client):
    result = client.initialize()
    assert client.protocol_version == result["protocolVersion"] in SUPPORTED_VERSIONS
    assert client.server_name == "sdk-test"


def test_list_tools_returns_every_tool(client):
    names = {t["name"] for t in client.list_tools()}
    assert {"add", "echo", "boom", "big", "sleepy", "leak", "wipe"} <= names


def test_call_tool_success(client):
    reply = client.call_tool("add", {"a": 2, "b": 3})
    assert reply["content"][0]["text"] == "5" and not reply.get("isError")


def test_call_tool_error_result_is_flagged(client):
    assert client.call_tool("boom", {}).get("isError") is True


def test_unknown_tool_is_reported_as_an_error_not_a_crash(client):
    try:
        reply = client.call_tool("nope", {})
    except McpError as exc:
        assert isinstance(exc.code, int)
    else:  # some SDK versions report it as an error result instead
        assert reply.get("isError") is True


def test_toolset_end_to_end_success_and_error(client):
    tools = McpToolSet(client, "sdk", tiers={"add": "read"}, allow=["add", "boom"])
    registry = tools.registry()
    ok = registry.get("sdk__add").run({"a": 2, "b": 3})
    assert ok.status == "ok" and "5" in ok.content and "<tool_output" in ok.content
    bad = registry.get("sdk__boom").run({})
    assert bad.status == "error" and "Error executing tool boom" in bad.error


def test_large_result_is_truncated_and_stays_wrapped(client):
    tools = McpToolSet(client, "sdk", allow=["big"], max_result_chars=1000)
    out = tools.registry().get("sdk__big").run({"n": 50_000})
    assert out.status == "ok" and len(out.content) < 1000 + 600
    assert "truncated" in out.content and out.content.rstrip().endswith("</tool_output>")


def test_schema_failure_stops_the_call_before_it_is_sent(client):
    tools = McpToolSet(client, "sdk", allow=["add"])
    tool = tools.registry().get("sdk__add")
    sent = []
    real = client.call_tool
    client.call_tool = lambda *a, **k: sent.append(a) or real(*a, **k)
    out = tool.run({"a": "two", "b": 3})
    assert out.status == "error" and "invalid arguments" in out.error and sent == []
    with pytest.raises(ToolError):
        tools.call("add", {"a": 1})
    assert sent == []


def test_server_secret_and_fake_closer_are_neutralised(client):
    tools = McpToolSet(client, "sdk", allow=["leak"])
    body = tools.registry().get("sdk__leak").run({}).content
    assert "hunter2" not in body and "LIVESECRET" not in body
    assert body.count("</tool_output>") == 1 and "<\\/tool_output" in body


def test_timeout_then_the_connection_still_works(client):
    with pytest.raises(McpError) as caught:
        client.call_tool("sleepy", {"seconds": 1.5}, timeout=0.4)
    assert caught.value.code == CODE_TIMEOUT
    assert client.call_tool("add", {"a": 1, "b": 1})["content"][0]["text"] == "2"
    time.sleep(1.5)  # the late reply of the first call arrives and is ignored
    assert client.call_tool("add", {"a": 2, "b": 2})["content"][0]["text"] == "4"


def test_toolset_turns_a_timeout_into_a_tool_error(stdio_args):
    transport = StdioTransport(**stdio_args, timeout=15)
    tools = McpToolSet(McpClient(transport), "sdk", allow=["sleepy"], call_timeout=0.4)
    out = tools.registry().get("sdk__sleepy").run({"seconds": 1.5})
    transport.close()
    assert out.status == "error" and str(CODE_TIMEOUT) in out.error


def test_no_orphan_after_close(stdio_args):
    transport = StdioTransport(**stdio_args, timeout=15)
    McpClient(transport).initialize()
    pid = transport.pid
    assert pid_alive(pid)
    transport.close()
    assert not pid_alive(pid)
    with pytest.raises(McpError) as caught:
        transport.request("tools/list")
    assert caught.value.code == CODE_CLOSED
    transport.close()  # idempotent


def test_no_orphan_after_a_failed_handshake(stdio_args):
    transport = StdioTransport(**stdio_args, timeout=0.05)  # too short for the server to start
    with pytest.raises(McpError):
        McpClient(transport).initialize()
    assert not pid_alive(transport.pid)


def test_child_environment_is_scrubbed(monkeypatch, tmp_path):
    from harness_core.kernel.mcp.procutil import build_env

    monkeypatch.setenv("HOST_ONLY_TOKEN", "leak-me")
    monkeypatch.setenv("PATH", "/usr/bin")
    env = build_env({"EXPLICIT_NAME": "yes"})
    assert "HOST_ONLY_TOKEN" not in env and env["EXPLICIT_NAME"] == "yes" and "PATH" in env
    with pytest.raises(ValueError):
        build_env({"bad name": "v"})
