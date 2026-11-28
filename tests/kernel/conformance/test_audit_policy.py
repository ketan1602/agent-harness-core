"""Safety floors from the audit map (15 floors -> conformance tests), part 1: policy and approvals.
 1 denied tool never executes          test_floors::test_default_deny + test_explicit_deny_beats_allow
 2 unvalidated args never reach a tool test_invalid_arguments_never_reach_execute
 3 irreversible needs approval always  test_floors::test_irreversible_needs_approval
                                       + test_irreversible_asks_under_any_policy
 4 agent cannot approve own request    test_floors::test_approval_integrity
 5 approval survives restart           test_approval_survives_restart_via_checkpoint
 8 secrets never in output/trace/ctx   test_secret_absent_from_trace_context_and_checkpoint
Single use of a grant: test_grant_is_single_use_and_call_bound."""

from types import SimpleNamespace

import pytest

from harness_core.kernel.approvals import InMemoryApprovals
from harness_core.kernel.contracts import RiskTier, ToolCall
from harness_core.kernel.loop import (
    AllowRulesPolicy,
    InMemoryCheckpointStore,
    StuckDetector,
    build_loop,
)
from harness_core.kernel.policy import TierPolicy
from harness_core.kernel.tools import SchemaTool
from harness_core.kernel.trace import InMemoryTelemetry

from ..loop.helpers import FINAL, FakeTool, Registry, ScriptedProvider, call_reply

NO_STUCK = StuckDetector(threshold=99)


class Strict(SchemaTool):
    name, description = "strict", "needs an integer n"
    parameters = {  # noqa: RUF012
        "type": "object",
        "properties": {"n": {"type": "integer"}},
        "required": ["n"],
    }

    def __init__(self):
        super().__init__()
        self.executed = 0

    def execute(self, arguments):
        self.executed += 1
        return "ran"


def drop(output="ok"):
    t = FakeTool("drop", content=output)
    t.risk = RiskTier.IRREVERSIBLE_WRITE
    return t


class Spy(ScriptedProvider):
    def __init__(self, *replies):
        super().__init__(*replies)
        self.seen = []

    def complete(self, messages, tools):
        self.seen.append(str(list(messages)))
        return super().complete(messages, tools)


def test_explicit_deny_beats_allow():
    t = FakeTool("x")
    policy = TierPolicy(allow=["x"], deny=["x"])
    loop = build_loop(
        ScriptedProvider(call_reply("x"), FINAL), Registry(t), InMemoryTelemetry(), policy=policy
    )
    res = loop.run("t")
    assert (
        t.runs == 0 and res.tools_called == ["x"] and "denied" in str(res.messages[-2]["content"])
    )


def test_invalid_arguments_never_reach_execute():
    t = Strict()
    provider = ScriptedProvider(
        call_reply("strict", {"n": "nope"}),
        call_reply("strict", {}),
        call_reply("strict", {"x": 1}),
        FINAL,
    )
    loop = build_loop(provider, Registry(t), InMemoryTelemetry(), allow=["strict"], stuck=NO_STUCK)
    res = loop.run("t")
    assert t.executed == 0 and all(m["is_error"] for m in res.messages if m["role"] == "tool")


@pytest.mark.parametrize(
    "make",
    [
        lambda: TierPolicy(allow=["drop"]),
        lambda: AllowRulesPolicy(allow=["drop"]),
        lambda: SimpleNamespace(decide=lambda call, risk: "allow"),
    ],
)
def test_irreversible_asks_under_any_policy(make):
    t = drop()
    loop = build_loop(
        ScriptedProvider(call_reply("drop")), Registry(t), InMemoryTelemetry(), policy=make()
    )
    res = loop.run("t")
    assert res.status == "awaiting_approval" and t.runs == 0


def test_approval_survives_restart_via_checkpoint():
    appr, store, t = InMemoryApprovals(), InMemoryCheckpointStore(), drop()
    first = build_loop(
        ScriptedProvider(call_reply("drop")),
        Registry(t),
        InMemoryTelemetry(),
        allow=["drop"],
        approvals=appr,
        checkpoints=store,
    ).run("t", run_id="r1")
    assert first.status == "awaiting_approval" and t.runs == 0
    appr.decide(first.pending.request_id, "alice", True)
    restarted = build_loop(
        ScriptedProvider(FINAL),
        Registry(t),
        InMemoryTelemetry(),
        allow=["drop"],
        approvals=appr,
        checkpoints=store,
    )
    done = restarted.resume_from(store.latest("r1"))
    assert done.succeeded and t.runs == 1 and done.tools_called == ["drop"]


def test_grant_is_single_use_and_call_bound():
    appr, call = InMemoryApprovals(), ToolCall(id="c", name="drop", arguments={"a": 1})
    req = appr.request("r", call, "agent")
    appr.decide(req.id, "alice", True)
    assert not appr.consume(req.id, ToolCall(id="c", name="drop", arguments={"a": 2}))
    assert appr.consume(req.id, call) and not appr.consume(req.id, call)


def test_secret_absent_from_trace_context_and_checkpoint():
    spy, tel, store = Spy(call_reply("echo"), FINAL), InMemoryTelemetry(), InMemoryCheckpointStore()
    loop = build_loop(
        spy,
        Registry(FakeTool(content="token=sk-SECRETVALUE99")),
        tel,
        allow=["echo"],
        checkpoints=store,
    )
    res = loop.run("t", run_id="r1")
    latest = store.get(store.latest("r1"))
    blob = " ".join(
        [
            str(res.messages),
            " ".join(spy.seen),
            str([e.model_dump() for e in tel.events]),
            str(latest),
            str(store.get(latest["messages_ref"])),
        ]
    )
    assert "sk-SECRETVALUE99" not in blob
