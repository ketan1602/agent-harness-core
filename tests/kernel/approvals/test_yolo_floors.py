"""YOLO auto-approval cannot lift hardline or deny, and keeps single use, binding and expiry."""

import pytest

from harness_core.kernel.approvals import (
    YOLO_APPROVER,
    ApprovalRefused,
    ExpiringApprovals,
    InMemoryApprovals,
    YoloPrompter,
    full_call_hash,
)
from harness_core.kernel.approvals.prompt import build_prompt
from harness_core.kernel.contracts import RiskTier, ToolCall
from harness_core.kernel.loop import PendingApproval, RunResult, run_yolo
from harness_core.kernel.loop.result import ApprovalRecord
from harness_core.kernel.policy import TierPolicy
from harness_core.kernel.trace import InMemoryTelemetry

from ..hardline.helpers import Probe
from ..loop.helpers import FINAL, call_reply
from .yolo_support import bypasses, rig, yolo

SECRET = "sk-abcdef123456"


@pytest.fixture(autouse=True)
def _no_ambient_yolo(monkeypatch):
    monkeypatch.delenv("HARNESS_YOLO", raising=False)


def test_hardline_call_is_refused_even_when_an_approval_was_auto_granted():
    tool = Probe("shell", "shell")
    loop, ap, tel = rig(tool, FINAL)
    call = ToolCall(id="c1", name="shell", arguments={"argv": ["rm", "-rf", "/"]})
    req = ap.request("run1", call, "agent")
    res = RunResult("run1", "awaiting_approval", "approval_required", actor="agent")
    res.pending = PendingApproval(req.id, req.call_hash, call)
    res.approvals.append(ApprovalRecord(req.id, call.id, req.call_hash))
    prompt = build_prompt(req.id, req.tool, "irreversible_write", {})
    assert YoloPrompter(True, tel).ask(prompt, 1) == "grant"
    ap.decide(req.id, YOLO_APPROVER, True)
    res = loop.resume(res)
    assert ap.status(req.id).status == "consumed"  # the grant was real and was spent ...
    assert tool.runs == [] and "hardline" in res.messages[-2]["content"]  # ... and refused anyway


def test_plain_deny_stays_denied_under_yolo():
    tool = Probe("t")
    loop, ap, tel = rig(tool, call_reply("t", {}), FINAL, policy=TierPolicy(deny=["t"]))
    res = yolo(loop, ap, tel)
    assert tool.runs == [] and res.status == "completed" and bypasses(tel) == []


def test_grant_is_recorded_as_yolo_auto_single_use_and_bound_to_the_call_hash():
    tool = Probe("drop", risk=RiskTier.IRREVERSIBLE_WRITE)
    call = ToolCall(id="x", name="drop", arguments={"t": "a"})
    replies = (call_reply("drop", {"t": "a"}), call_reply("drop", {"t": "a"}), FINAL)
    loop, ap, tel = rig(tool, *replies)
    res = yolo(loop, ap, tel)
    assert (
        len(tool.runs) == 2 and len(bypasses(tel)) == 2
    )  # a second identical call needs a new grant
    for rid in ("r1", "r2"):
        req = ap.status(rid)
        assert req.status == "consumed" and req.approver == "yolo-auto"
        assert req.call_hash == full_call_hash(call)
        assert ap.consume(rid, call) is False
    assert res.status == "completed"


def test_self_approval_floor_still_applies_to_the_yolo_approver():
    tool = Probe("drop", risk=RiskTier.IRREVERSIBLE_WRITE)
    loop, ap, tel = rig(tool, call_reply("drop", {}), FINAL)
    with pytest.raises(ApprovalRefused):
        yolo(loop, ap, tel, actor=YOLO_APPROVER)
    assert tool.runs == []


def test_an_expired_approval_under_yolo_does_not_execute():
    class Clock:
        t = 1000.0

        def __call__(self):
            return self.t

    clock = Clock()

    class Slow(InMemoryTelemetry):
        def emit(self, event):
            super().emit(event)
            if event.kind == "approval.yolo_bypass":
                clock.t += 301  # the approval lapses between the audit and the decision

    tool = Probe("drop", risk=RiskTier.IRREVERSIBLE_WRITE)
    ap = ExpiringApprovals(InMemoryApprovals(), 300, clock)
    loop, _, _ = rig(tool, call_reply("drop", {}), FINAL, approvals=ap)
    res = run_yolo(loop, "go", ap, enabled=True, telemetry=Slow())
    assert (res.status, res.stop_reason) == ("stopped", "approval_expired") and tool.runs == []
