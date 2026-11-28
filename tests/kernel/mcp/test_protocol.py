"""Handshake, version negotiation, pagination and protocol violations against a small hand-written
stdio server, plus process cleanup on every failure path."""

import sys
import time

import pytest

from harness_core.kernel.mcp import McpClient, McpError, StdioTransport
from harness_core.kernel.mcp.errors import CODE_CLOSED, CODE_PROTOCOL, CODE_TIMEOUT, CODE_TRANSPORT

from .conftest import SERVERS, pid_alive

PLAIN = str(SERVERS / "plain_server.py")


def spawn(mode, *extra, **kw):
    return StdioTransport(sys.executable, [PLAIN, mode, *extra], timeout=kw.pop("timeout", 5), **kw)


def test_server_may_downgrade_to_an_older_supported_version():
    transport = spawn("oldversion")
    client = McpClient(transport)
    client.initialize()
    assert client.protocol_version == "2024-11-05"
    transport.close()


@pytest.mark.parametrize("mode", ["badversion", "notools"])
def test_unsupported_version_or_missing_tools_capability_fails_and_cleans_up(mode):
    transport = spawn(mode)
    with pytest.raises(McpError) as caught:
        McpClient(transport).initialize()
    assert caught.value.code == CODE_PROTOCOL and not pid_alive(transport.pid)


def test_pagination_follows_cursors():
    transport = spawn("paged")
    names = [t["name"] for t in McpClient(transport).list_tools()]
    transport.close()
    assert names == ["t0", "t1", "t2", "t3", "t4"]


def test_endless_pagination_hits_the_hard_page_limit():
    transport = spawn("forever")
    with pytest.raises(McpError, match="page limit"):
        McpClient(transport, max_pages=3).list_tools()
    transport.close()


def test_repeated_cursor_and_malformed_page_are_protocol_errors():
    for mode in ("loopcursor", "badpage"):
        transport = spawn(mode)
        with pytest.raises(McpError) as caught:
            McpClient(transport).list_tools()
        transport.close()
        assert caught.value.code == CODE_PROTOCOL


def test_server_requests_are_refused_with_method_not_found():
    transport = spawn("serverreq")
    tools = McpClient(transport).list_tools()
    transport.close()
    assert tools[0]["description"] == "refusal_code=-32601"


def test_no_reply_is_a_timeout_and_the_child_is_gone_after_the_failed_handshake():
    transport = spawn("noreply", timeout=0.3)
    started = time.monotonic()
    with pytest.raises(McpError) as caught:
        McpClient(transport).initialize()
    assert caught.value.code == CODE_TIMEOUT and time.monotonic() - started < 5
    assert not pid_alive(transport.pid)


def test_server_crash_mid_call_is_a_closed_error_and_no_orphan():
    transport = spawn("crash")
    client = McpClient(transport)
    client.initialize()
    with pytest.raises(McpError) as caught:
        client.call_tool("t0", {})
    assert caught.value.code == CODE_CLOSED and not pid_alive(transport.pid)


def test_oversize_output_line_is_a_violation_and_the_child_is_terminated():
    transport = spawn("oversize", max_line_bytes=4096)
    client = McpClient(transport)
    client.initialize()
    with pytest.raises(McpError, match="size limit") as caught:
        client.call_tool("t0", {})
    assert caught.value.code == CODE_PROTOCOL and not pid_alive(transport.pid)


def test_a_child_that_ignores_stdin_close_and_sigterm_is_killed_with_its_group(tmp_path):
    pidfile = tmp_path / "grandchild.pid"
    transport = spawn("ignoreterm", str(pidfile))
    deadline = time.monotonic() + 10
    while not pidfile.exists() and time.monotonic() < deadline:
        time.sleep(0.05)
    grandchild = int(pidfile.read_text())
    assert pid_alive(transport.pid) and pid_alive(grandchild)
    transport.close()
    time.sleep(0.2)
    assert not pid_alive(transport.pid) and not pid_alive(grandchild)


def test_missing_command_and_bad_arguments_are_loud():
    with pytest.raises(McpError) as caught:
        StdioTransport("/nonexistent/definitely-not-here")
    assert caught.value.code == CODE_TRANSPORT
    with pytest.raises(ValueError, match="command"):
        StdioTransport("")
    with pytest.raises(ValueError):
        StdioTransport(sys.executable, timeout=0)
    transport = spawn("paged")
    with pytest.raises(ValueError):
        McpClient(transport, max_pages=0)
    transport.close()
