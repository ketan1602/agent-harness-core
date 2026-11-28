"""The real OpenAICompatProvider driving the real kernel AgentLoop over a mock transport.
Guards the seam the two were built against separately: reply shape, usage keys, repaired calls."""

import json

from harness_core.kernel.contracts import RiskTier, ToolResult
from harness_core.kernel.loop import Limits, build_loop
from harness_core.kernel.tools import LocalSandbox, workspace_tools
from harness_core.kernel.trace import InMemoryTelemetry
from tests.kernel.provider.support import TOOLS, ok


class Refund:
    name, risk, idempotent = "issue_refund", RiskTier.READ, True

    def __init__(self):
        self.seen = []

    def run(self, arguments):
        self.seen.append(arguments)
        return ToolResult(call_id="x", status="ok", content="refunded")


class Registry:
    def __init__(self, tool):
        self._tool = tool

    def get(self, name):
        return self._tool if name == self._tool.name else None

    def specs(self):
        return TOOLS  # the provider needs OpenAI function definitions to repair argument types


def prefixed_call(amount):
    args = json.dumps({"amount": amount})
    return [{"id": "c1", "function": {"name": "functions.issue_refund", "arguments": args}}]


def test_provider_reply_runs_through_the_loop_with_repairs_applied(make):
    provider, _, _ = make([ok(tool_calls=prefixed_call("150")), ok(content="done")])
    tool = Refund()
    loop = build_loop(provider, Registry(tool), InMemoryTelemetry(), allow=["issue_refund"])
    result = loop.run("refund the customer")
    assert result.succeeded and result.tools_called == ["issue_refund"]
    assert tool.seen == [{"amount": 150.0}]  # `functions.` stripped, numeric string converted


def test_token_usage_reaches_the_loop_trace(make):
    provider, _, _ = make([ok(content="done", usage={"prompt_tokens": 7, "completion_tokens": 3})])
    tel = InMemoryTelemetry()
    build_loop(provider, Registry(Refund()), tel, allow=[]).run("hi")
    calls = [e for e in tel.events if e.kind == "model_call"]
    assert [(e.fields["tokens_in"], e.fields["tokens_out"]) for e in calls] == [(7, 3)]


def test_cost_cap_fires_when_the_gateway_reports_cost(make):
    usage = {"prompt_tokens": 1, "completion_tokens": 1, "cost": 0.6}
    replies = [ok(tool_calls=prefixed_call("1"), usage=usage)] * 3 + [
        ok(content="done", usage=usage)
    ]
    provider, _, _ = make(replies)
    loop = build_loop(
        provider,
        Registry(Refund()),
        InMemoryTelemetry(),
        allow=["issue_refund"],
        limits=Limits(max_cost=1.0),
    )
    result = loop.run("t")
    assert not result.succeeded and result.stop_reason == "max_cost"


def test_real_tool_registry_specs_drive_provider_repair(make, tmp_path):
    """The kernel registry's OpenAI specs feed the provider's repair: the `functions.` prefix is
    stripped and the output reaches the real read_file."""
    (tmp_path / "a.txt").write_text("hello")
    args = json.dumps({"path": "a.txt"})
    call = [{"id": "c1", "function": {"name": "functions.read_file", "arguments": args}}]
    provider, _, _ = make([ok(tool_calls=call), ok(content="done")])
    reg = workspace_tools(tmp_path, LocalSandbox(tmp_path))
    result = build_loop(provider, reg, InMemoryTelemetry(), allow=["read_file"]).run("read a.txt")
    tool_msg = next(m for m in result.messages if m["role"] == "tool")
    assert result.succeeded and result.tools_called == ["read_file"]
    assert not tool_msg["is_error"] and "hello" in tool_msg["content"]


def test_repair_kinds_reach_the_run_result(make):
    provider, _, _ = make([ok(tool_calls=prefixed_call("150")), ok(content="done")])
    loop = build_loop(provider, Registry(Refund()), InMemoryTelemetry(), allow=["issue_refund"])
    result = loop.run("refund")
    assert result.repairs and sum(result.repairs.values()) >= 1
