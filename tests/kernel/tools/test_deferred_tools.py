"""Deferred tool loading: threshold, search activation, activation never widens what is allowed."""

import json

import pytest

from harness_core.kernel.tools import DeferralConfig, DeferredRegistry, ToolRegistry
from harness_core.kernel.tools.deferred import ENV_MAX_SCHEMA_CHARS, ENV_MAX_TOOLS
from tests.kernel.tools.helpers import make_tool


def _reg(n=6):
    tools = [make_tool("read_file", "read a file"), make_tool("grep", "search text")]
    tools += [make_tool(f"k8s_tool_{i}", f"manage kubernetes thing {i}") for i in range(n)]
    tools.append(make_tool("delete_ns", "delete a kubernetes namespace"))
    return ToolRegistry(tools)


def _names(specs):
    return {s["function"]["name"] for s in specs}


def _deferred(**kw):
    kw.setdefault("allowed", lambda n: n != "delete_ns")
    kw.setdefault("always_on", ["read_file"])
    kw.setdefault("config", DeferralConfig(max_tools=3))
    return DeferredRegistry(_reg(), **kw)


def test_below_threshold_everything_listed():
    reg = _deferred(config=DeferralConfig(max_tools=100))
    assert len(reg.specs()) == 9 and reg.get("search_tools") is None


def test_above_threshold_only_search_and_always_on_listed():
    assert _names(_deferred().specs()) == {"search_tools", "read_file"}


def test_schema_size_threshold():
    reg = _deferred(config=DeferralConfig(max_tools=1000, max_schema_chars=100))
    assert _names(reg.specs()) == {"search_tools", "read_file"}


def test_search_returns_specs_and_activates():
    reg = _deferred()
    out = json.loads(reg.get("search_tools").run({"query": "kubernetes"}).content)
    assert {s["function"]["name"] for s in out} <= _names(reg.specs()) and len(out) == 5
    assert reg.get(out[0]["function"]["name"]) is not None


def test_not_activated_tool_is_unknown():
    assert _deferred().get("grep") is None


def test_disallowed_tool_never_found_or_activated():
    reg = _deferred()
    out = reg.get("search_tools").run({"query": "delete namespace"}).content
    assert "delete_ns" not in out and "delete_ns" not in _names(reg.specs())
    assert reg.get("delete_ns") is None


def test_empty_query_is_an_error():
    assert _deferred().get("search_tools").run({"query": "  "}).failed


def test_reset_deactivates():
    reg = _deferred()
    reg.get("search_tools").run({"query": "grep"})
    assert reg.get("grep") is not None
    reg.reset()
    assert reg.get("grep") is None


def test_activated_tool_keeps_its_declared_risk_tier():
    # A lax predicate widens what is listed; the tier a policy sees is still the tool's own.
    reg = _deferred(allowed=lambda n: True)
    reg.get("search_tools").run({"query": "delete"})
    assert reg.get("delete_ns").risk.value == "read"
    assert reg.get("search_tools").risk.value == "read"


def test_search_then_run_activated_tool():
    reg = _deferred()
    reg.get("search_tools").run({"query": "grep"})
    assert "ran grep" in reg.get("grep").run({}).content


def test_config_from_env():
    assert DeferralConfig.from_env({ENV_MAX_TOOLS: "7"}).max_tools == 7
    with pytest.raises(ValueError):
        DeferralConfig.from_env({ENV_MAX_TOOLS: "x"})
    with pytest.raises(ValueError):
        DeferralConfig.from_env({ENV_MAX_TOOLS: "0"})
    with pytest.raises(ValueError):
        DeferralConfig.from_env({ENV_MAX_SCHEMA_CHARS: "-5"})


def test_config_error_names_the_variable_not_the_value():
    with pytest.raises(ValueError) as exc:
        DeferralConfig.from_env({ENV_MAX_TOOLS: "hunter2"})
    assert ENV_MAX_TOOLS in str(exc.value) and "hunter2" not in str(exc.value)
