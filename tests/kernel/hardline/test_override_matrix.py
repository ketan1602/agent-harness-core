"""Nothing can run a hardline call: allow rule, approved=True, a granted and consumed approval, a
permissive policy, a YOLO wrapper, resume after approval. A merely dangerous call needs and accepts
an approval."""

import pytest

from harness_core.kernel.approvals import InMemoryApprovals
from harness_core.kernel.approvals.yolo import YoloPolicy
from harness_core.kernel.loop import Limits, build_loop
from harness_core.kernel.loop.executor import ToolExecutor
from harness_core.kernel.loop.result import PendingApproval
from harness_core.kernel.loop.tracer import Tracer
from harness_core.kernel.policy import TierPolicy
from harness_core.kernel.trace import InMemoryTelemetry

from ..loop.helpers import FINAL, ScriptedProvider, call_reply
from .helpers import AllowAll, Probe, Registry

HARDLINE = [
    ("shell", "shell", {"argv": ["rm", "-rf", "/"]}),
    ("shell", "shell", {"argv": ["sh", "-c", "rm -rf ~"]}),
    ("shell", "shell", {"argv": ["mkfs.ext4", "/dev/sda1"]}),
    ("run_sql", "sql", {"sql": "DROP DATABASE prod"}),
    ("run_sql", "sql", {"sql": "SELECT 1; drop schema   prod ;"}),
    ("delete_database", None, {"name": "prod"}),
    ("functions.wipe_database", None, {}),
]
DANGEROUS = [
    ("shell", "shell", {"argv": ["rm", "-rf", "./build"]}),
    ("shell", "shell", {"argv": ["git", "push"]}),
    ("run_sql", "sql", {"sql": "DROP TABLE scratch"}),
    ("run_sql", "sql", {"sql": "DELETE FROM t"}),
]


def loop_for(tool, *, policy=None, allow=(), ask=(), approvals=None, replies=None):
    tel = InMemoryTelemetry()
    provider = ScriptedProvider(*(replies or []))
    loop = build_loop(
        provider, Registry(tool), tel, allow=allow, ask=ask, policy=policy, approvals=approvals,
        limits=Limits(max_steps=6),
    )  # fmt: skip
    return loop, tel


def one_call(name, args):
    return [call_reply(name, args), FINAL]


@pytest.fixture(params=HARDLINE, ids=[f"{h[0]}-{i}" for i, h in enumerate(HARDLINE)])
def hard(request):
    name, surface, args = request.param
    return Probe(name, surface), name, args


@pytest.mark.parametrize(
    "mode", ["allow_rule", "permissive_policy", "yolo", "yolo_ask_rule", "allow_and_ask_rules"]
)
def test_policy_modes_cannot_run_hardline(hard, mode):
    tool, name, args = hard
    policies = {
        "allow_rule": {"allow": [tool.name]},
        "permissive_policy": {"policy": AllowAll()},
        "yolo": {"policy": YoloPolicy(AllowAll(), enabled=True)},
        "yolo_ask_rule": {"policy": YoloPolicy(TierPolicy(ask=[tool.name]), enabled=True)},
        "allow_and_ask_rules": {"allow": [tool.name], "ask": [tool.name]},
    }
    loop, tel = loop_for(tool, replies=one_call(name, args), **policies[mode])
    res = loop.run("task")
    assert tool.runs == []
    assert res.status == "completed" and res.pending is None
    assert [e.fields["decision"] for e in tel.events if e.kind == "tool_call"] == ["deny"]


def test_approved_flag_cannot_run_hardline(hard):
    tool, name, args = hard
    execu = ToolExecutor(Registry(tool), AllowAll(), Tracer(InMemoryTelemetry(), "r", float))
    from harness_core.kernel.contracts import ToolCall

    out = execu.execute(ToolCall(id="c", name=name, arguments=args), approved=True)
    assert tool.runs == [] and out.decision == "deny"
    assert out.result.error.startswith("denied: hardline ")


def test_granted_and_consumed_approval_cannot_run_hardline(hard):
    from harness_core.kernel.contracts import ToolCall

    tool, name, args = hard
    call, approvals = ToolCall(id="c", name=name, arguments=args), InMemoryApprovals()
    req = approvals.request("r", call, "agent")
    approvals.decide(req.id, "alice", True)
    assert approvals.consume(req.id, call) is True  # a real, single-use, call-bound grant
    execu = ToolExecutor(Registry(tool), AllowAll(), Tracer(InMemoryTelemetry(), "r", float))
    assert execu.execute(call, approved=True).decision == "deny" and tool.runs == []


def test_resume_after_approval_cannot_run_hardline(hard):
    tool, name, args = hard
    approvals = InMemoryApprovals()
    other = Probe("other_tool")
    from harness_core.kernel.contracts import RiskTier, ToolCall

    other.risk = RiskTier.IRREVERSIBLE_WRITE
    both = Registry(tool, other)
    tel = InMemoryTelemetry()
    loop = build_loop(
        ScriptedProvider(call_reply("other_tool", {}), FINAL), both, tel,
        allow=[tool.name, "other_tool"], approvals=approvals, limits=Limits(max_steps=6),
    )  # fmt: skip
    res = loop.run("task")
    assert res.status == "awaiting_approval"
    bad = ToolCall(id="evil", name=name, arguments=args)
    req = approvals.request(res.run_id, bad, res.actor)
    approvals.decide(req.id, "alice", True)
    res.pending = PendingApproval(req.id, req.call_hash, bad)
    done = loop.resume(res)
    assert tool.runs == [] and other.runs == []
    assert done.status != "awaiting_approval"
    assert [e.fields["decision"] for e in tel.events if e.kind == "tool_call"][-1] == "deny"


def test_denial_is_traced_with_rule_id_and_category_only(hard):
    tool, name, args = hard
    loop, tel = loop_for(tool, allow=[tool.name], replies=one_call(name, args))
    loop.run("task")
    events = [e for e in tel.events if e.kind == "hardline_denied"]
    assert len(events) == 1 and set(events[0].fields) == {"rule_id", "category"}


@pytest.mark.parametrize(("name", "surface", "args"), DANGEROUS)
def test_dangerous_call_needs_and_accepts_an_approval(name, surface, args):
    tool, approvals = Probe(name, surface), InMemoryApprovals()
    loop, _ = loop_for(tool, allow=[name], approvals=approvals, replies=one_call(name, args))
    res = loop.run("task")
    assert res.status == "awaiting_approval" and tool.runs == []
    approvals.decide(res.approval_request_id, "alice", True)
    done = loop.resume(res)
    assert tool.runs == [args] and done.succeeded


@pytest.mark.parametrize(("name", "surface", "args"), DANGEROUS)
def test_dangerous_call_is_not_run_by_a_permissive_policy(name, surface, args):
    tool = Probe(name, surface)
    loop, _ = loop_for(tool, policy=AllowAll(), replies=one_call(name, args))
    assert loop.run("task").status == "awaiting_approval" and tool.runs == []


def test_denied_approval_keeps_a_dangerous_call_unrun():
    tool, approvals = Probe("shell", "shell"), InMemoryApprovals()
    args = {"argv": ["git", "push"]}
    loop, _ = loop_for(tool, allow=["shell"], approvals=approvals, replies=one_call("shell", args))
    res = loop.run("task")
    approvals.decide(res.approval_request_id, "alice", False)
    loop.resume(res)
    assert tool.runs == []
