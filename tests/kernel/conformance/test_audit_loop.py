"""Safety floors from the audit map, part 2: compaction, trace, hooks, verification, limits.
 6 compaction keeps goals/pending      test_floors::test_compaction_protects_goals
                                       + test_compaction_keeps_goal_and_protected_results
 7 compaction never splits pairs       test_compaction_never_splits_call_result_pairs
 9 trace cannot be disabled            test_floors::test_trace_always_on + test_trace_has_no_off_switch
10 core hooks fixed                    test_core_hooks_cannot_be_removed_or_reordered
11 stop vetoed without evidence        test_floors::test_verify_gate
                                       + test_failed_verification_vetoes_stop_and_loop_continues
12 every limit halts cleanly           test_every_limit_halts_cleanly
13 non-idempotent never retried        test_floors::test_idempotent_only_retry
15 succeeded_verified needs evidence   test_succeeded_verified_without_evidence_is_rejected"""

import inspect
import itertools
from types import SimpleNamespace

import pytest

from harness_core.kernel.context import Compactor
from harness_core.kernel.contracts import InvocationResponse
from harness_core.kernel.loop import (
    AgentLoop,
    InMemoryCheckpointStore,
    Limits,
    StuckDetector,
    VerifyGate,
    build_loop,
)
from harness_core.kernel.trace import InMemoryTelemetry

from ..loop.helpers import FINAL, FakeClock, FakeTool, Registry, ScriptedProvider, call_reply

NO_STUCK = StuckDetector(threshold=99)


def history(n):
    msgs = [{"role": "user", "content": "GOAL: fix"}]
    for i in range(n):
        call = {"id": f"c{i}", "name": "t", "arguments": {}}
        msgs += [
            {"role": "assistant", "content": "", "tool_calls": [call]},
            {"role": "tool", "tool_call_id": f"c{i}", "content": "x" * 400},
        ]
    return msgs


def test_compaction_never_splits_call_result_pairs():
    msgs = history(12)
    Compactor(threshold_tokens=100, keep_recent=2).compact(msgs, {"c1"})
    calls = [c["id"] for m in msgs for c in m.get("tool_calls") or ()]
    assert calls == [m["tool_call_id"] for m in msgs if m["role"] == "tool"]
    for i, m in enumerate(msgs):
        for c in m.get("tool_calls") or ():
            assert msgs[i + 1]["tool_call_id"] == c["id"]


def test_compaction_keeps_goal_and_protected_results():
    msgs = history(12)
    Compactor(threshold_tokens=100, keep_recent=1).compact(msgs, {"c2"})
    protected = next(m for m in msgs if m.get("tool_call_id") == "c2")
    assert msgs[0]["content"] == "GOAL: fix" and protected["content"] == "x" * 400


def test_trace_has_no_off_switch():
    for kw in ({"trace": False}, {"trace_filter": lambda e: False}, {"telemetry": None}):
        with pytest.raises(TypeError):
            build_loop(ScriptedProvider(FINAL), Registry(), InMemoryTelemetry(), **kw)
    params = inspect.signature(AgentLoop.__init__).parameters
    assert not [p for p in params if "filter" in p or p in ("trace", "tracer")]
    tel = InMemoryTelemetry()
    build_loop(ScriptedProvider(FINAL), Registry(), tel).run("t")
    assert (tel.events[0].kind, tel.events[-1].kind) == ("run_started", "run_stopped")


def test_core_hooks_cannot_be_removed_or_reordered():
    with pytest.raises(TypeError):
        build_loop(ScriptedProvider(FINAL), Registry(), InMemoryTelemetry(), hooks=[])
    tel = InMemoryTelemetry()
    replies = [call_reply(args={"i": i}) for i in range(4)] + [FINAL]
    build_loop(
        ScriptedProvider(*replies),
        Registry(FakeTool(content="x" * 2000)),
        tel,
        allow=["echo"],
        stuck=NO_STUCK,
        compactor=Compactor(threshold_tokens=300, keep_recent=1),
        checkpoints=InMemoryCheckpointStore(),
    ).run("t")
    wanted = ("compaction", "model_call", "checkpoint_saved")
    kinds = [e.kind for e in tel.events if e.kind in wanted]
    assert "compaction" in kinds
    assert all(b == "model_call" for a, b in itertools.pairwise(kinds) if a == "compaction")
    assert all(
        "checkpoint_saved" in kinds[i + 1 : i + 3] for i, k in enumerate(kinds) if k == "model_call"
    )


def test_failed_verification_vetoes_stop_and_loop_continues():
    fail = SimpleNamespace(exit_code=1, stdout="", stderr="red")
    sandbox = SimpleNamespace(run_command=lambda cmd: fail)
    provider = ScriptedProvider(FINAL)
    gate = VerifyGate(sandbox, ["pytest"], max_retries=2)
    loop = build_loop(
        provider, Registry(), InMemoryTelemetry(), limits=Limits(max_steps=10), verify=gate
    )
    res = loop.run("t")
    assert provider.calls == 3 and res.status == "verify_failed" and not res.succeeded


@pytest.mark.parametrize(
    ("limits", "reason", "reply"),
    [
        (Limits(max_steps=2), "max_steps", call_reply()),
        (Limits(max_cost=1.0), "max_cost", call_reply(cost=0.6)),
        (Limits(max_tokens=10), "max_tokens", call_reply()),
        (Limits(max_wall_seconds=25), "wall_clock", call_reply()),
    ],
)
def test_every_limit_halts_cleanly(limits, reason, reply):
    tel = InMemoryTelemetry()
    loop = build_loop(
        ScriptedProvider(reply),
        Registry(FakeTool()),
        tel,
        allow=["echo"],
        limits=limits,
        stuck=NO_STUCK,
        clock=FakeClock(),
    )
    res = loop.run("t")
    assert (res.status, res.stop_reason) == ("stopped", reason) and not res.succeeded
    assert [e.fields["reason"] for e in tel.events if e.kind == "limit"] == [reason]
    assert tel.events[-1].kind == "run_stopped"


def test_succeeded_verified_without_evidence_is_rejected():
    for evidence in ((), ("", "  ")):
        with pytest.raises(ValueError, match="evidence"):
            InvocationResponse(run_id="r", status="succeeded_verified", evidence=evidence)
    ok = InvocationResponse(run_id="r", status="succeeded_verified", evidence=("pytest exit 0",))
    assert ok.evidence
