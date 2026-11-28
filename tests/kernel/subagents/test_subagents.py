import pytest

from harness_core.kernel.approvals import InMemoryApprovals
from harness_core.kernel.loop import Limits
from harness_core.kernel.policy import TierPolicy
from harness_core.kernel.subagents import (
    ParentConfig,
    ScopedTools,
    SubagentRefused,
    SubagentSpec,
    cap_limits,
    spawn,
)
from harness_core.kernel.trace import InMemoryTelemetry
from tests.kernel.loop.helpers import FINAL, FakeTool, Registry, ScriptedProvider, call_reply


class Spy(ScriptedProvider):
    def __init__(self, *r):
        super().__init__(*r)
        self.seen = []

    def complete(self, messages, tools):
        self.seen.append((list(messages), list(tools)))
        return super().complete(messages, tools)


def parent(provider, *tools, allow=("echo", "other"), **kw):
    return ParentConfig(
        provider,
        Registry(*tools),
        InMemoryTelemetry(),
        TierPolicy(allow=allow),
        InMemoryApprovals(),
        run_id="p1",
        **kw,
    )


def test_tool_outside_scope_never_runs():
    echo, other = FakeTool("echo"), FakeTool("other")
    p = parent(ScriptedProvider(call_reply("other"), FINAL), echo, other)
    res = spawn(p, SubagentSpec("s", "be brief", tools=("echo",)), "task")
    assert other.runs == 0
    assert res.evidence[0].startswith("other ") and res.evidence[0].endswith("error")


def test_unknown_tool_refused_at_spawn():
    p = parent(ScriptedProvider(FINAL), FakeTool("echo"))
    with pytest.raises(SubagentRefused):
        spawn(p, SubagentSpec("s", "x", tools=("echo", "nope")), "t")
    assert p.provider.calls == 0


def test_allow_list_cannot_be_widened_beyond_parent_scope():
    """A subagent that is itself a parent can only hand down what it was given."""
    echo, other = FakeTool("echo"), FakeTool("other")
    p = parent(ScriptedProvider(FINAL), echo, other)
    narrowed = ParentConfig(
        p.provider,
        ScopedTools(p.tools, ("echo",)),
        p.telemetry,
        p.policy,
        p.approvals,
        run_id="p1.sub",
    )
    with pytest.raises(SubagentRefused):
        spawn(narrowed, SubagentSpec("g", "x", tools=("echo", "other")), "t")
    assert p.provider.calls == 0 and other.runs == 0


def test_scoped_tools_hide_everything_outside_the_allow_list():
    scoped = ScopedTools(Registry(FakeTool("echo"), FakeTool("other")), ("echo",))
    assert scoped.get("other") is None and scoped.get("echo") is not None
    assert [s["name"] for s in scoped.specs()] == ["echo"]


def test_child_sees_only_task_and_own_instructions():
    spy = Spy(FINAL)
    p = parent(spy, FakeTool("echo"))
    spawn(p, SubagentSpec("s", "CHILD-RULES", tools=("echo",)), "the task")
    msgs, tools = spy.seen[0]
    assert [m["role"] for m in msgs] == ["system", "user"]
    assert msgs[1]["content"] == "the task" and msgs[0]["content"] == "CHILD-RULES"
    assert [t["name"] for t in tools] == ["echo"]


def test_child_budget_capped_by_parent_remaining():
    p = parent(
        ScriptedProvider(FINAL),
        limits=Limits(max_steps=10, max_cost=1.0, max_wall_seconds=100, max_tokens=1000),
        used_steps=7,
        used_cost=0.75,
        used_tokens=900,
        used_seconds=40,
    )
    big = Limits(max_steps=50, max_cost=5.0, max_wall_seconds=999, max_tokens=99999)
    c = cap_limits(p, big)
    assert (c.max_steps, c.max_cost, c.max_wall_seconds, c.max_tokens) == (3, 0.25, 60, 100)
    assert cap_limits(p, Limits(max_steps=2)).max_steps == 2


def test_exhausted_parent_budget_runs_no_model_call():
    p = parent(ScriptedProvider(FINAL), FakeTool("echo"), limits=Limits(max_steps=3), used_steps=3)
    res = spawn(p, SubagentSpec("s", "x"), "t")
    assert res.status == "stopped" and res.stop_reason == "max_steps" and p.provider.calls == 0


def test_denied_tool_in_child_is_denied():
    echo = FakeTool("echo")
    p = parent(ScriptedProvider(call_reply("echo"), FINAL), echo, allow=())
    res = spawn(p, SubagentSpec("s", "x", tools=("echo",)), "t")
    denied = [
        e for e in p.telemetry.events if e.kind == "tool_call" and e.fields["decision"] == "deny"
    ]
    assert echo.runs == 0 and denied and res.evidence[0].endswith("error")


def test_parent_trace_records_spawn_and_result_summary_only():
    final = {
        "content": "SECRET-FINDING",
        "tool_calls": [],
        "usage": {"tokens_in": 4, "tokens_out": 3, "cost": 0.5},
    }
    p = parent(ScriptedProvider(final), FakeTool("echo"))
    res = spawn(p, SubagentSpec("s", "x"), "t")
    ev = [e for e in p.telemetry.events if e.run_id == "p1"]
    assert [e.kind for e in ev] == ["subagent_spawned", "subagent_result"]
    assert res.parent_trace_seq == 2
    assert (
        "SECRET-FINDING" not in str([e.fields for e in ev]) and ev[1].fields["summary_chars"] == 14
    )
    assert (res.status, res.summary, res.tokens, res.cost) == (
        "completed",
        "SECRET-FINDING",
        7,
        0.5,
    )
    assert res.trace_ref == ev[1].fields["child_run_id"]
