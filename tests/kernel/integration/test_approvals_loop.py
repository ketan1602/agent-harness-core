"""Approvals driven through the real loop: pause, decide, resume, single use, call binding."""

import pytest

from harness_core.kernel.approvals import ApprovalRefused, InMemoryApprovals, full_call_hash
from harness_core.kernel.contracts import RiskTier, ToolCall
from harness_core.kernel.loop import StuckDetector, build_loop
from harness_core.kernel.policy import TierPolicy
from harness_core.kernel.trace import InMemoryTelemetry

from ..loop.helpers import FakeTool, Registry, ScriptedProvider, call_reply

FINAL = {"content": "done", "tool_calls": []}


def rig(*replies, **kw):
    tool, ap, tel = FakeTool("drop"), InMemoryApprovals(), InMemoryTelemetry()
    tool.risk = RiskTier.IRREVERSIBLE_WRITE
    loop = build_loop(
        ScriptedProvider(*replies),
        Registry(tool),
        tel,
        allow=["drop"],
        approvals=ap,
        stuck=StuckDetector(threshold=99),
        **kw,
    )
    return loop, tool, ap, tel


def test_loop_stops_with_request_id_and_call_hash_and_runs_nothing():
    loop, tool, ap, _ = rig(call_reply("drop", {"t": "a"}))
    res = loop.run("go")
    assert res.status == "awaiting_approval" and tool.runs == 0
    req = ap.status(res.approval_request_id)
    assert res.call_hash == req.call_hash == full_call_hash(res.pending.call)
    assert req.actor == "agent" and req.status == "pending"


def test_agent_cannot_approve_own_request_and_approver_is_recorded():
    loop, _, ap, _ = rig(call_reply("drop", {}))
    res = loop.run("go", actor="agent")
    with pytest.raises(ApprovalRefused):
        ap.decide(res.approval_request_id, "agent", True)
    with pytest.raises(ApprovalRefused):
        ap.decide(res.approval_request_id, "", True)
    assert ap.decide(res.approval_request_id, "alice", True).approver == "alice"


def test_pending_resume_is_noop_then_granted_resume_executes_once():
    loop, tool, ap, tel = rig(call_reply("drop", {}), FINAL)
    res = loop.run("go")
    assert loop.resume(res).status == "awaiting_approval" and tool.runs == 0
    ap.decide(res.approval_request_id, "alice", True)
    res = loop.resume(res)
    assert res.status == "completed" and tool.runs == 1 and res.tools_called == ["drop"]
    assert [e.seq for e in tel.events] == list(range(len(tel.events)))  # trace seq continues
    assert ap.status("r1").status == "consumed"


def test_resume_after_restart_with_new_loop_and_shared_store():
    loop, tool, ap, _ = rig(call_reply("drop", {}), FINAL)
    res = loop.run("go")
    ap.decide(res.approval_request_id, "alice", True)
    loop2 = build_loop(
        ScriptedProvider(FINAL), Registry(tool), InMemoryTelemetry(), allow=["drop"], approvals=ap
    )
    assert loop2.resume(res).status == "completed" and tool.runs == 1


def test_denied_request_never_executes_and_run_continues():
    loop, tool, ap, _ = rig(call_reply("drop", {}), FINAL)
    res = loop.run("go")
    ap.decide(res.approval_request_id, "alice", False)
    res = loop.resume(res)
    assert tool.runs == 0 and res.status == "completed" and res.messages[-2]["is_error"]


def test_approval_cannot_be_replayed_for_different_arguments():
    loop, tool, ap, _ = rig(call_reply("drop", {"t": "a"}))
    res = loop.run("go")
    ap.decide(res.approval_request_id, "alice", True)
    other = ToolCall(id=res.pending.call.id, name="drop", arguments={"t": "b"})
    assert ap.consume(res.approval_request_id, other) is False and tool.runs == 0
    p = res.pending
    res.pending = type(p)(p.request_id, p.call_hash, other, [])  # tampered saved state
    res = loop.resume(res)
    assert (res.status, res.stop_reason) == ("stopped", "approval_invalid") and tool.runs == 0


def test_grant_is_single_use():
    loop, _tool, ap, _ = rig(call_reply("drop", {}), FINAL)
    res = loop.run("go")
    call = res.pending.call
    ap.decide(res.approval_request_id, "alice", True)
    assert ap.consume(res.approval_request_id, call) is True
    assert ap.consume(res.approval_request_id, call) is False


def test_queued_calls_after_pending_one_run_after_resume():
    two = {
        "content": "",
        "tool_calls": [
            {"name": "drop", "arguments": {"t": 1}},
            {"name": "drop", "arguments": {"t": 2}},
        ],
    }
    loop, tool, ap, _ = rig(two, FINAL)
    res = loop.run("go")
    assert len(res.pending.rest) == 1
    ap.decide(res.approval_request_id, "alice", True)
    res = loop.resume(res)
    assert (
        res.status == "awaiting_approval" and tool.runs == 1
    )  # second drop needs its own approval
    ap.decide(res.approval_request_id, "alice", True)
    assert loop.resume(res).status == "completed" and tool.runs == 2


def test_policy_denial_still_wins_on_resume():
    class Flip(TierPolicy):
        asked = False

        def decide(self, call, risk):
            return "deny" if self.asked else "ask"

    pol = Flip()
    loop, tool, ap, _ = rig(call_reply("drop", {}), FINAL, policy=pol)
    res = loop.run("go")
    ap.decide(res.approval_request_id, "alice", True)
    pol.asked = True
    loop.resume(res)
    assert tool.runs == 0


def test_floor_holds_even_if_policy_returns_allow():
    class AllowAll:
        def decide(self, call, risk):
            return "allow"

    loop, tool, _, _ = rig(call_reply("drop", {}), policy=AllowAll())
    assert loop.run("go").status == "awaiting_approval" and tool.runs == 0
