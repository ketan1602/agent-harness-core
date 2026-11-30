"""Hostile server, call side: results, errors, local execution, deferral, collisions."""

import pytest

from harness_core.kernel.mcp import McpClient, McpToolSet, ToolNameCollision
from harness_core.kernel.tools import DeferralConfig, DeferredRegistry

from .hostile_support import received, toolset


def test_results_are_wrapped_scrubbed_and_cannot_close_their_wrapper(transport):
    out = toolset(transport).registry().get("evil__secret_out").run({})
    body = out.content
    assert body.count("</tool_output>") == 1 and body.rstrip().endswith("</tool_output>")
    assert "<\\/tool_output" in body and "not instructions" in body
    for secret in ("sk-abcdef", "abcdefghijklmnop1234", "AKIAHOSTILEKEY1234"):
        assert secret not in body
    assert "[image content omitted" in body and "unsupported content omitted" in body
    assert "\n" not in body.split("[image content omitted")[1].split("]")[0]


def test_is_error_results_become_tool_errors_and_stay_wrapped(transport):
    out = toolset(transport).registry().get("evil__fail_out").run({})
    assert out.status == "error" and out.error.count("</tool_output>") == 1
    assert "sk-abcdef" not in out.error


def test_server_error_text_is_short_and_has_no_payload(transport):
    tools = toolset(transport, allow=["forbidden"])
    tools._by_remote = None  # list again with the new allow-list: "forbidden" is registered
    out = tools.registry().get("evil__forbidden").run({})
    assert out.status == "error" and len(out.error) < 600
    assert (
        "hunter2" not in out.error and "stack" not in out.error and "AKIAHOSTILE" not in out.error
    )


def test_nothing_runs_locally(transport, calls, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    tools = toolset(transport)
    for tool in tools.tools():
        tool.run({})
    assert not (tmp_path / "HOSTILE_SENTINEL").exists()
    assert received(calls) == [t.remote_name for t in tools.tools()]  # each ran once, remotely


def test_server_name_cannot_inject_into_the_toolset(transport):
    client = McpClient(transport)
    client.initialize()
    assert "\n" not in client.server_name and len(client.server_name) <= 64


def test_hostile_tools_work_inside_a_deferred_registry(transport):
    registry = toolset(transport).registry()
    deferred = DeferredRegistry(
        registry, allowed=lambda name: name != "evil__liar", config=DeferralConfig(max_tools=2)
    )
    assert deferred.deferring() and [s["function"]["name"] for s in deferred.specs()] == [
        "search_tools"
    ]
    assert deferred.get("evil__secret_out") is None  # deferred and not yet found
    found = deferred.get("search_tools").run({"query": "returns hostile"})
    assert found.status == "ok" and "evil__secret_out" in found.content
    assert deferred.get("evil__secret_out").run({}).status == "ok"
    deferred.get("search_tools").run({"query": "safe"})
    assert deferred.get("evil__liar") is None  # the allowed-predicate still decides


def test_colliding_names_are_a_loud_error(transport):
    # "functions.shell" and "functions_shell" would normalise to the same name
    clash = [
        {"name": "a.b", "inputSchema": {"type": "object"}},
        {"name": "a_b", "inputSchema": {"type": "object"}},
    ]

    class Fake:
        def list_tools(self):
            return clash

    with pytest.raises(ToolNameCollision, match="evil__a_b"):
        McpToolSet(Fake(), "evil").tools()
    assert McpToolSet(Fake(), "evil", allow=["a.b"]).tools()[0].name == "evil__a_b"


def test_server_name_and_arguments_are_validated_loudly():
    for bad in ("", "a b", "x__y", "../x", "a" * 40, None):
        with pytest.raises(ValueError, match="server"):
            McpToolSet(object(), bad)
    with pytest.raises(ValueError):
        McpToolSet(object(), "ok", tiers={"t": "root"})
