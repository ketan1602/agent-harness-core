"""run_interactive end to end: real build_loop, TierPolicy, InMemoryApprovals, scripted provider."""

import pytest

from harness_core.kernel.approvals import (
    ApprovalRefused,
    CallbackPrompter,
    ExpiringApprovals,
    InMemoryApprovals,
)
from harness_core.kernel.contracts import RiskTier
from harness_core.kernel.loop import StuckDetector, build_loop, run_interactive
from harness_core.kernel.policy import TierPolicy
from harness_core.kernel.trace import InMemoryTelemetry

from ..loop.helpers import FINAL, FakeTool, Registry, ScriptedProvider, call_reply

SECRET = "sk-abcdef123456"


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def rig(*replies, approvals=None, answer="grant", risk=RiskTier.IRREVERSIBLE_WRITE):
    tool, tel = FakeTool("drop"), InMemoryTelemetry()
    tool.risk = risk
    ap = approvals or InMemoryApprovals()
    seen = []

    def fn(summary, timeout_s):
        seen.append((summary, timeout_s))
        return answer(summary) if callable(answer) else answer

    loop = build_loop(
        ScriptedProvider(*replies),
        Registry(tool),
        tel,
        policy=TierPolicy(allow=["drop"]),
        approvals=ap,
        stuck=StuckDetector(threshold=99),
    )
    return loop, tool, ap, tel, CallbackPrompter(fn), seen


def drive(loop, prompter, ap, tel=None, **kw):
    return run_interactive(
        loop, "go", prompter, ap, "alice", tools=loop._tools, telemetry=tel, **kw
    )


def test_grant_executes_the_call_once_and_the_run_completes():
    loop, tool, ap, tel, prompter, seen = rig(call_reply("drop", {"t": "a"}), FINAL)
    res = drive(loop, prompter, ap, tel)
    assert res.status == "completed" and tool.runs == 1 and res.tools_called == ["drop"]
    assert len(seen) == 1 and seen[0][1] == 300.0
    assert ap.status("r1").status == "consumed" and ap.status("r1").approver == "alice"
    assert [e.seq for e in tel.events] == list(range(len(tel.events)))


def test_prompt_shows_tool_risk_and_rule_for_the_pending_call():
    loop, _, ap, _, prompter, seen = rig(call_reply("drop", {"t": "a"}), FINAL)
    drive(loop, prompter, ap, rule_for=lambda c: "irreversible needs approval")
    prompt = seen[0][0]
    assert (prompt.tool, prompt.risk) == ("drop", "irreversible_write")
    assert prompt.rule == "irreversible needs approval" and "t='a'" in prompt.arguments


def test_deny_does_not_execute_and_the_model_sees_a_failed_call():
    loop, tool, ap, _, prompter, _ = rig(call_reply("drop", {}), FINAL, answer="deny")
    res = drive(loop, prompter, ap)
    assert res.status == "completed" and tool.runs == 0
    assert ap.status("r1").status == "denied"
    failed = [m for m in res.messages if m["role"] == "tool"]
    assert failed[0]["is_error"] and failed[0]["content"] == "denied by approver"


def test_timeout_denies_is_reported_as_timeout_and_never_executes():
    loop, tool, ap, tel, prompter, _ = rig(call_reply("drop", {}), FINAL, answer="timeout")
    res = drive(loop, prompter, ap, tel, timeout_s=7.0)
    assert res.status == "completed" and tool.runs == 0 and ap.status("r1").status == "denied"
    events = [e for e in tel.events if e.kind == "approval_prompt"]
    assert [e.fields["outcome"] for e in events] == ["timeout"]
    assert tel.counters["approval_prompts"] == 1


def test_unknown_answer_is_a_deny():
    loop, tool, ap, tel, prompter, _ = rig(call_reply("drop", {}), FINAL, answer="sure")
    res = drive(loop, prompter, ap, tel)
    assert tool.runs == 0 and res.status == "completed" and ap.status("r1").status == "denied"


def test_expired_approval_never_executes_and_ends_the_run():
    clock = Clock()
    ap = ExpiringApprovals(InMemoryApprovals(), 300, clock)
    loop, tool, _, tel, _, _ = rig(call_reply("drop", {}), FINAL, approvals=ap)

    def slow_human(summary, timeout_s):
        clock.t += 301  # the approval lapses while the human is deciding
        return "grant"

    res = drive(loop, CallbackPrompter(slow_human), ap, tel)
    assert (res.status, res.stop_reason) == ("stopped", "approval_expired") and tool.runs == 0
    assert res.messages[-1]["is_error"] and "expired" in res.messages[-1]["content"]
    assert [e.fields["outcome"] for e in tel.events if e.kind == "approval_prompt"] == ["expired"]


def test_resume_of_an_expired_pending_run_ends_it_with_the_call_denied():
    clock = Clock()
    ap = ExpiringApprovals(InMemoryApprovals(), 300, clock)
    loop, tool, _, _, _, _ = rig(call_reply("drop", {}), FINAL, approvals=ap)
    res = loop.run("go")
    assert res.status == "awaiting_approval"
    clock.t += 300
    res = loop.resume(res)
    assert (res.status, res.stop_reason) == ("stopped", "approval_expired") and tool.runs == 0
    assert res.pending is None and res.approvals[0].state == "expired"
    assert res.messages[-1]["role"] == "tool" and res.messages[-1]["is_error"]


def test_grant_before_expiry_still_runs_after_the_deadline():
    clock = Clock()
    ap = ExpiringApprovals(InMemoryApprovals(), 300, clock)
    loop, tool, _, _, _, _ = rig(call_reply("drop", {}), FINAL, approvals=ap)
    res = loop.run("go")
    ap.decide(res.approval_request_id, "alice", True)
    clock.t += 10_000
    assert loop.resume(res).status == "completed" and tool.runs == 1


def test_self_approval_raises_before_any_prompt():
    loop, tool, ap, _, prompter, seen = rig(call_reply("drop", {}), FINAL)
    with pytest.raises(ApprovalRefused, match="other than the run's actor"):
        run_interactive(loop, "go", prompter, ap, "agent")
    assert seen == [] and tool.runs == 0 and ap.status("r1").status == "pending"


def test_self_approval_floor_in_the_approvals_still_raises_through_the_driver():
    loop, tool, ap, _, prompter, _ = rig(call_reply("drop", {}), FINAL)
    with pytest.raises(ApprovalRefused):
        run_interactive(loop, "go", prompter, ap, "alice", actor="alice")
    assert tool.runs == 0


def test_two_approvals_in_one_run_are_each_prompted():
    replies = (call_reply("drop", {"t": "a"}), call_reply("drop", {"t": "b"}), FINAL)
    answers = iter(["grant", "deny"])
    loop, tool, ap, _, prompter, seen = rig(*replies, answer=lambda s: next(answers))
    res = drive(loop, prompter, ap)
    assert res.status == "completed" and tool.runs == 1 and len(seen) == 2


def test_secret_in_arguments_never_reaches_the_prompt_or_telemetry():
    loop, _, ap, tel, prompter, seen = rig(call_reply("drop", {"api_key": SECRET}), FINAL)
    drive(loop, prompter, ap, tel)
    assert SECRET not in repr(seen) and SECRET not in repr(tel.events)
