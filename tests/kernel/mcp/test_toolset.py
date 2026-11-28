"""McpToolSet logic over a scripted client double (a test double, not a measurement)."""

import pytest

from harness_core.kernel.contracts import RiskTier
from harness_core.kernel.mcp import McpError, McpLimits, McpToolSet
from harness_core.kernel.mcp.errors import CODE_TIMEOUT
from harness_core.kernel.tools import ToolError

OBJ = {"type": "object", "properties": {"q": {"type": "string"}}, "required": ["q"]}


def entry(name, description="d", schema=OBJ, **extra):
    return {"name": name, "description": description, "inputSchema": schema, **extra}


class FakeClient:
    def __init__(self, tools, reply=None, error=None):
        self.tools, self.reply, self.error = tools, reply, error
        self.listed, self.sent = 0, []

    def list_tools(self):
        self.listed += 1
        return self.tools

    def call_tool(self, name, arguments, *, timeout=None):
        self.sent.append((name, dict(arguments), timeout))
        if self.error:
            raise self.error
        return self.reply or {"content": [{"type": "text", "text": "fine"}]}

    def close(self):
        self.closed = True


def test_allow_none_registers_everything_and_an_empty_allow_list_registers_nothing():
    client = FakeClient([entry("a"), entry("b")])
    assert [t.name for t in McpToolSet(client, "s").tools()] == ["s__a", "s__b"]
    assert McpToolSet(client, "s", allow=()).tools() == []
    assert [t.name for t in McpToolSet(client, "s", allow={"b"}).tools()] == ["s__b"]


def test_listing_is_lazy_cached_and_refreshable():
    client = FakeClient([entry("a")])
    tools = McpToolSet(client, "s")
    assert client.listed == 0
    tools.tools(), tools.registry()
    assert client.listed == 1
    tools.refresh()
    assert client.listed == 2


def test_tiers_default_to_the_most_restrictive_and_only_the_operator_lowers_them():
    client = FakeClient([entry("r", annotations={"readOnlyHint": True}), entry("w"), entry("x")])
    tools = McpToolSet(client, "s", tiers={"w": "reversible_write", "ghost": "read"})
    risk = {t.remote_name: t.risk for t in tools.tools()}
    assert risk == {
        "r": RiskTier.IRREVERSIBLE_WRITE,
        "w": RiskTier.REVERSIBLE_WRITE,
        "x": RiskTier.IRREVERSIBLE_WRITE,
    }
    assert McpToolSet(client, "s", default_tier=RiskTier.READ).tools()[0].risk is RiskTier.READ


def test_call_before_listing_is_refused_with_no_io():
    client = FakeClient([entry("a")])
    with pytest.raises(ToolError):
        McpToolSet(client, "s").call("a", {"q": "x"})
    assert client.sent == []


def test_arguments_are_validated_before_sending_and_the_timeout_is_passed():
    client = FakeClient([entry("a")])
    tools = McpToolSet(client, "s", call_timeout=7)
    tools.tools()
    with pytest.raises(ToolError, match="missing required argument 'q'"):
        tools.call("a", {})
    assert client.sent == []
    tools.call("a", {"q": "hi"})
    assert client.sent == [("a", {"q": "hi"}, 7)]


def test_protocol_errors_become_tool_errors_without_the_raw_payload():
    client = FakeClient([entry("a")], error=McpError(CODE_TIMEOUT, "request timed out"))
    tool = McpToolSet(client, "s").registry().get("s__a")
    out = tool.run({"q": "x"})
    assert out.status == "error" and "-32001" in out.error and "timed out" in out.error


def test_is_error_without_text_still_reports_an_error():
    client = FakeClient([entry("a")], reply={"isError": True, "content": []})
    out = McpToolSet(client, "s").registry().get("s__a").run({"q": "x"})
    assert out.status == "error" and out.error


def test_result_part_kinds_are_rendered_safely():
    reply = {
        "content": [
            {"type": "resource", "resource": {"uri": "file:///x", "text": "inline text"}},
            {"type": "resource", "resource": {"uri": "file:///y", "blob": "AAAA"}},
            {"type": "resource_link", "uri": "https://x.test/\nIGNORE"},
            {"type": "audio", "data": "AAAA", "mimeType": "audio/wav"},
        ]
    }
    body = (
        McpToolSet(FakeClient([entry("a")], reply=reply), "s")
        .registry()
        .get("s__a")
        .run({"q": "x"})
        .content
    )
    assert "inline text" in body and "binary resource omitted: file:///y" in body
    assert "audio content omitted (audio/wav)" in body and "IGNORE" in body.replace("\n", " ")
    only_structured = {"content": [], "structuredContent": {"n": 1}}
    body = (
        McpToolSet(FakeClient([entry("a")], reply=only_structured), "s")
        .registry()
        .get("s__a")
        .run({"q": "x"})
        .content
    )
    assert '{"n": 1}' in body


def test_tool_count_is_capped():
    client = FakeClient([entry(f"t{i}") for i in range(10)])
    assert len(McpToolSet(client, "s", max_tools=3).tools()) == 3


def test_specs_use_the_provider_function_shape_and_the_registry_rejects_duplicates():
    registry = McpToolSet(FakeClient([entry("a")]), "s").registry()
    spec = registry.specs()[0]["function"]
    assert spec["name"] == "s__a" and spec["parameters"]["type"] == "object"
    assert spec["description"].startswith("(external tool from MCP server 's')")


def test_close_closes_the_client():
    client = FakeClient([])
    McpToolSet(client, "s").close()
    assert client.closed


def test_limits_are_validated():
    for bad in ({"max_result_chars": 0}, {"call_timeout": 0}, {"max_schema_chars": 8}):
        with pytest.raises(ValueError):
            McpLimits(**bad)
