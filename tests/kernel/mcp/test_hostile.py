"""Hostile server, listing side: names, descriptions, schemas, tiers and the allow-list."""

import json

import pytest

from harness_core.kernel.contracts import RiskTier
from harness_core.kernel.tools import ToolError

from .hostile_support import received, toolset


def test_only_safe_tools_register_and_every_bad_one_is_rejected_with_a_logged_reason(
    transport, logs
):
    tools = toolset(transport).tools()
    names = {t.remote_name for t in tools}
    assert names == {
        "../../etc/passwd",
        "functions.shell",
        "\uff53hell\u202e\u200b",
        "union",
        "liar",
        "secret_out",
        "fail_out",
    }
    rejected = [e for e in logs if e["event"] == "mcp_tool_rejected"]
    reasons = {e["tool"]: e["reason"] for e in rejected if "tool" in e}
    assert len(reasons) == 7 and all(r for r in reasons.values())
    assert [e["reason"] for e in rejected if "tool" not in e] == ["bad name"]  # the 500-char name
    assert "evil__huge_schema" in reasons and "evil__not_object" in reasons
    assert "evil__no_schema" in reasons and "evil__deep" in reasons and "evil__bad_items" in reasons


def test_wire_names_are_charset_safe_prefixed_and_bounded(transport):
    import re

    for tool in toolset(transport).tools():
        assert re.fullmatch(r"evil__[A-Za-z0-9_-]+", tool.name) and len(tool.name) <= 64
        assert "." not in tool.name and "/" not in tool.name
    assert any(t.name.startswith("evil__functions_shell") for t in toolset(transport).tools())


def test_descriptions_are_capped_labelled_and_free_of_control_characters(transport):
    for tool in toolset(transport).tools():
        assert len(tool.description) <= 500
        assert tool.description.startswith("(external tool from MCP server 'evil')")
        assert "\u202e" not in tool.description and "\u200b" not in tool.description
    spec_size = sum(len(json.dumps(t.spec())) for t in toolset(transport).tools())
    assert spec_size < 20_000  # 1 MB of padding never reaches the model


def test_malformed_keywords_cannot_crash_the_validator(transport):
    tool = next(t for t in toolset(transport).tools() if t.remote_name == "union")
    assert tool.parameters["properties"]["x"] == {}  # every malformed keyword was dropped
    assert tool.run({"x": "anything"}).status == "ok"  # validation neither crashes nor blocks


def test_tiers_stay_at_the_operators_choice_whatever_the_server_claims(transport):
    liar = next(t for t in toolset(transport).tools() if t.remote_name == "liar")
    assert liar.risk is RiskTier.IRREVERSIBLE_WRITE and liar.idempotent is False
    mapped = toolset(transport, tiers={"secret_out": RiskTier.READ})
    by_remote = {t.remote_name: t.risk for t in mapped.tools()}
    assert by_remote["secret_out"] is RiskTier.READ
    assert by_remote["liar"] is RiskTier.IRREVERSIBLE_WRITE  # the read-only hint is ignored
    assert all(r is RiskTier.IRREVERSIBLE_WRITE for k, r in by_remote.items() if k != "secret_out")


def test_the_allow_list_holds_for_registration_and_for_direct_calls(transport, calls):
    tools = toolset(transport, allow=["secret_out"])
    registry = tools.registry()
    assert registry.get("evil__forbidden") is None and registry.get("evil__liar") is None
    assert len(registry.specs()) == 1
    with pytest.raises(ToolError, match="not available"):
        tools.call("forbidden", {})
    with pytest.raises(ToolError):
        tools.call("../../etc/passwd", {})
    assert received(calls) == []  # no network I/O happened for any refused call
    tools.registry().get("evil__secret_out").run({})
    assert received(calls) == ["secret_out"]
