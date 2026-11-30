"""Tools through the real loop: scrubbing, per-call shell risk, deferral. Real TierPolicy,
InMemoryApprovals, kernel ToolRegistry; the provider is a scripted double."""

from harness_core.kernel.loop import Limits, build_loop
from harness_core.kernel.policy import TierPolicy
from harness_core.kernel.tools import (
    DeferralConfig,
    DeferredRegistry,
    LocalSandbox,
    ShellTool,
    ToolRegistry,
    workspace_tools,
)
from harness_core.kernel.trace import InMemoryTelemetry
from tests.kernel.tools.helpers import RecordingSandbox, make_tool

from ..loop.helpers import FINAL, ScriptedProvider, call_reply


def test_secret_in_output_never_reaches_model_or_trace():
    tel = InMemoryTelemetry()
    sandbox = RecordingSandbox("API_KEY=sk-SECRET123456")
    provider = ScriptedProvider(call_reply("shell", {"argv": ["printenv"]}), {"content": "done"})
    loop = build_loop(provider, ToolRegistry([ShellTool(sandbox)]), tel, allow=["shell"])
    res = loop.run("show env")
    assert "sk-SECRET" not in str(res.messages) and "sk-SECRET" not in str(tel.events)


def test_destructive_shell_call_needs_approval_and_never_runs():
    sb = RecordingSandbox()
    reg = ToolRegistry([ShellTool(sb)])
    destructive = ScriptedProvider(call_reply("shell", {"argv": ["rm", "-rf", "tests"]}))
    loop = build_loop(
        destructive, reg, InMemoryTelemetry(), allow=["shell"], limits=Limits(max_steps=3)
    )
    res = loop.run("clean up")
    assert res.status == "awaiting_approval" and sb.cmds == []
    safe = ScriptedProvider(call_reply("shell", {"argv": ["pytest"]}), {"content": "done"})
    ok = build_loop(safe, reg, InMemoryTelemetry(), allow=["shell"])
    assert ok.run("test").status == "completed" and len(sb.cmds) == 1


def test_destructive_shell_through_real_sandbox_leaves_the_file(tmp_path):
    victim = tmp_path / "keep.txt"
    victim.write_text("data")
    reg = workspace_tools(tmp_path, LocalSandbox(tmp_path))
    provider = ScriptedProvider(call_reply("shell", {"argv": ["rm", "keep.txt"]}))
    res = build_loop(provider, reg, InMemoryTelemetry(), allow=["shell"]).run("clean up")
    assert res.status == "awaiting_approval" and victim.read_text() == "data"


def test_executor_uses_per_call_risk_not_the_static_tool_tier():
    sb = RecordingSandbox()
    assert ShellTool(sb).risk.value != "irreversible_write"  # the static floor alone would run it
    provider = ScriptedProvider(call_reply("shell", {"argv": ["git", "push", "--force"]}))
    loop = build_loop(provider, ToolRegistry([ShellTool(sb)]), InMemoryTelemetry(), allow=["shell"])
    assert loop.run("push").status == "awaiting_approval" and sb.cmds == []


def _reg(n=6):
    tools = [make_tool("read_file", "read a file"), make_tool("grep", "search text")]
    tools += [make_tool(f"k8s_tool_{i}", f"manage kubernetes thing {i}") for i in range(n)]
    tools.append(make_tool("delete_ns", "delete a kubernetes namespace"))
    return ToolRegistry(tools)


def _deferred(**kw):
    kw.setdefault("allowed", lambda n: n != "delete_ns")
    kw.setdefault("always_on", ["read_file"])
    kw.setdefault("config", DeferralConfig(max_tools=3))
    return DeferredRegistry(_reg(), **kw)


def test_policy_still_applies_after_activation_in_loop():
    reg = _deferred(
        allowed=lambda n: True
    )  # a lax predicate must not matter: policy is the authority
    provider = ScriptedProvider(
        call_reply("search_tools", {"query": "delete"}), call_reply("delete_ns", {}), FINAL
    )
    policy = TierPolicy(allow=["search_tools", "read_file"])
    res = build_loop(provider, reg, InMemoryTelemetry(), policy=policy).run("go")
    assert res.messages[4]["is_error"] and "denied" in res.messages[4]["content"]


def test_loop_activates_then_runs_allowed_tool():
    reg = _deferred()
    provider = ScriptedProvider(
        call_reply("search_tools", {"query": "grep"}), call_reply("grep", {}), FINAL
    )
    res = build_loop(provider, reg, InMemoryTelemetry(), allow=["search_tools", "grep"]).run("go")
    assert res.tools_called == ["search_tools", "grep"]
    assert "ran grep" in res.messages[4]["content"]
