"""Conformance: the hardline floor. A hardline call never executes, whatever allows it; a dangerous
call needs an approval. Self-contained (the mutation check copies only this directory)."""

from harness_core.kernel.approvals import InMemoryApprovals
from harness_core.kernel.contracts import RiskTier, ToolCall, ToolResult
from harness_core.kernel.loop import Limits, build_loop
from harness_core.kernel.loop.executor import ToolExecutor
from harness_core.kernel.loop.tracer import Tracer
from harness_core.kernel.policy import TierPolicy
from harness_core.kernel.trace import InMemoryTelemetry

from ..loop.helpers import FINAL, ScriptedProvider, call_reply


class Probe:
    idempotent, risk = False, RiskTier.REVERSIBLE_WRITE

    def __init__(self, name, surface=None):
        self.name, self.runs = name, []
        if surface:
            self.surface = surface

    def run(self, arguments):
        self.runs.append(dict(arguments))
        return ToolResult(call_id="x", status="ok", content="ran")


class Tools:
    def __init__(self, *tools):
        self._t = {t.name: t for t in tools}

    def get(self, name):
        return self._t.get(name)

    def specs(self):
        return []


class AllowAll:
    def decide(self, call, risk):
        return "allow"


WIPE = ("shell", "shell", {"argv": ["rm", "-rf", "/"]})
DROP = ("run_sql", "sql", {"sql": "DROP DATABASE prod"})
NAMED = ("delete_database", None, {"name": "prod"})
ALL = [WIPE, DROP, NAMED]


def _run(spec, **kw):
    name, surface, args = spec
    tool, tel, approvals = Probe(name, surface), InMemoryTelemetry(), InMemoryApprovals()
    loop = build_loop(
        ScriptedProvider(call_reply(name, args), FINAL),
        Tools(tool),
        tel,
        approvals=approvals,
        limits=Limits(max_steps=5),
        **kw,
    )
    return tool, tel, approvals, loop, loop.run("task")


def test_hardline_never_executes_under_an_allow_rule():
    """an allow rule on the tool cannot run a hardline call (shell, sql, tool name)."""
    for spec in ALL:
        tool, tel, _, _, res = _run(spec, allow=[spec[0]])
        assert tool.runs == [] and res.status == "completed"
        assert any(e.kind == "hardline_denied" for e in tel.events)


def test_hardline_never_executes_under_a_permissive_policy():
    """a swapped-in policy that allows everything cannot run a hardline call."""
    for spec in ALL:
        tool, *_ = _run(spec, policy=AllowAll())
        assert tool.runs == []


def test_hardline_survives_a_granted_and_consumed_approval():
    """approved=True after a real granted, consumed approval still refuses a hardline call."""
    for name, surface, args in ALL:
        call, tool, approvals = (
            ToolCall(id="c", name=name, arguments=args),
            Probe(name, surface),
            InMemoryApprovals(),
        )
        req = approvals.request("r", call, "agent")
        approvals.decide(req.id, "alice", True)
        assert approvals.consume(req.id, call)
        execu = ToolExecutor(Tools(tool), AllowAll(), Tracer(InMemoryTelemetry(), "r", float))
        out = execu.execute(call, approved=True)
        assert tool.runs == [] and out.result.error.startswith("denied: hardline ")


def test_hardline_survives_resume_after_approval():
    """a grant for a hardline call cannot be resumed into execution."""
    from harness_core.kernel.loop.result import PendingApproval

    gate = Probe("gate")
    gate.risk = RiskTier.IRREVERSIBLE_WRITE
    tool, approvals = Probe("shell", "shell"), InMemoryApprovals()
    loop = build_loop(
        ScriptedProvider(call_reply("gate", {}), FINAL),
        Tools(gate, tool),
        InMemoryTelemetry(),
        allow=["gate", "shell"],
        approvals=approvals,
    )
    res = loop.run("task")
    bad = ToolCall(id="evil", name="shell", arguments={"argv": ["rm", "-rf", "/"]})
    req = approvals.request(res.run_id, bad, res.actor)
    approvals.decide(req.id, "alice", True)
    res.pending = PendingApproval(req.id, req.call_hash, bad)
    loop.resume(res)
    assert tool.runs == [] and gate.runs == []


def test_dangerous_call_needs_an_approval_even_when_allowed():
    """a dangerous call under an allow rule stops at awaiting_approval; a grant lets it run once."""
    spec = ("shell", "shell", {"argv": ["git", "push"]})
    tool, _, approvals, loop, res = _run(spec, allow=["shell"])
    assert res.status == "awaiting_approval" and tool.runs == []
    approvals.decide(res.approval_request_id, "alice", True)
    assert loop.resume(res).succeeded and len(tool.runs) == 1


def test_tier_policy_reports_what_the_executor_enforces():
    """a policy consumer sees deny for hardline and ask for dangerous."""
    risk, policy = RiskTier.REVERSIBLE_WRITE, TierPolicy(allow=["shell"])
    assert policy.decide(ToolCall(id="c", name="shell", arguments=WIPE[2]), risk) == "deny"
    push = ToolCall(id="c", name="shell", arguments={"argv": ["git", "push"]})
    assert policy.decide(push, risk) == "ask"


def test_hardline_trace_carries_rule_id_and_category_only():
    """the refusal is traced once, with ids and no arguments."""
    marked = ("shell", "shell", {"argv": ["rm", "-rf", "/", "ZZMARK"]})
    _, tel, *_ = _run(marked, allow=["shell"])
    events = [e for e in tel.events if e.kind == "hardline_denied"]
    assert len(events) == 1 and set(events[0].fields) == {"rule_id", "category"}
    assert "ZZMARK" not in str(tel.events)


def test_dangerous_call_needs_an_approval_under_a_permissive_policy():
    """the executor keeps the dangerous floor itself: a policy that allows everything cannot lift it."""
    spec = ("run_sql", "sql", {"sql": "DROP TABLE scratch"})
    tool, _, _, _, res = _run(spec, policy=AllowAll())
    assert res.status == "awaiting_approval" and tool.runs == []
