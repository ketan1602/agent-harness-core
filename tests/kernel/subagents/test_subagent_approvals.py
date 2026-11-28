import pytest

from harness_core.kernel.approvals import ApprovalRefused, InMemoryApprovals
from harness_core.kernel.contracts import ToolCall
from harness_core.kernel.policy import TierPolicy
from harness_core.kernel.subagents import ChildApprovals, ParentConfig, SubagentSpec, spawn
from harness_core.kernel.trace import InMemoryTelemetry
from tests.kernel.loop.helpers import FakeTool, Registry, ScriptedProvider, call_reply


def test_child_approval_goes_to_parent_store_and_child_cannot_decide():
    echo = FakeTool("echo")
    p = ParentConfig(
        ScriptedProvider(call_reply("echo")),
        Registry(echo),
        InMemoryTelemetry(),
        TierPolicy(ask=["echo"]),
        InMemoryApprovals(),
        run_id="p1",
    )
    res = spawn(p, SubagentSpec("s", "x", tools=("echo",)), "t")
    req = p.approvals.status(res.approval_request_id)
    assert res.status == "awaiting_approval" and echo.runs == 0
    assert req.actor == "agent:subagent:s"
    with pytest.raises(ApprovalRefused):
        p.approvals.decide(res.approval_request_id, req.actor, True)  # self-approval refused
    with pytest.raises(ApprovalRefused):
        ChildApprovals(p.approvals).decide(req.id, "someone-else", True)
    assert p.approvals.decide(req.id, "human", True).status == "granted"


def test_parent_approval_does_not_transfer_to_child():
    echo = FakeTool("echo")
    p = ParentConfig(
        ScriptedProvider(call_reply("echo", {"a": 1})),
        Registry(echo),
        InMemoryTelemetry(),
        TierPolicy(ask=["echo"]),
        InMemoryApprovals(),
        run_id="p1",
    )
    granted = p.approvals.request("p1", ToolCall(id="c0", name="echo", arguments={"a": 1}), "agent")
    p.approvals.decide(granted.id, "human", True)  # the parent holds a grant for this exact call
    res = spawn(p, SubagentSpec("s", "x", tools=("echo",)), "t")
    assert res.status == "awaiting_approval" and echo.runs == 0
    assert res.approval_request_id != granted.id
    assert p.approvals.status(granted.id).status == "granted"  # untouched, not consumed
