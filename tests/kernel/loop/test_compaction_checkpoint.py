"""Loop-dependent context tests: compaction trace, checkpoint resume, pending approval across a restart."""

from harness_core.kernel.context import Compactor
from harness_core.kernel.contracts import RiskTier
from harness_core.kernel.loop import InMemoryCheckpointStore, Limits, StuckDetector
from harness_core.kernel.trace import InMemoryTelemetry

from .helpers import (
    FINAL,
    FakeApprovals,
    FakeTool,
    Registry,
    ScriptedProvider,
    build_loop,
    call_reply,
)


def loop_with(provider, tool, **kw):
    t = InMemoryTelemetry()
    loop = build_loop(
        provider,
        Registry(tool),
        t,
        allow=[tool.name],
        limits=Limits(max_steps=10),
        stuck=StuckDetector(threshold=99),
        **kw,
    )
    return loop, t


def test_loop_compacts_with_counts_only_trace():
    big = FakeTool(content="SECRETBODY" * 200)
    provider = ScriptedProvider(*[call_reply(args={"i": i}) for i in range(5)], FINAL)
    loop, tel = loop_with(provider, big, compactor=Compactor(threshold_tokens=500, keep_recent=1))
    res = loop.run("goal text")
    ev = [e for e in tel.events if e.kind == "compaction"]
    keys = {"before_tokens", "after_tokens", "stubbed", "protected", "message_count"}
    assert res.succeeded and ev and set(ev[0].fields) == keys
    assert all(
        "SECRETBODY" not in str(e.fields) and "goal text" not in str(e.fields) for e in tel.events
    )
    assert res.messages[0]["content"] == "goal text"


def test_checkpoint_resume_after_kill():
    store = InMemoryCheckpointStore()
    tool = FakeTool()
    provider = ScriptedProvider(*[call_reply(args={"i": i}) for i in range(5)])
    loop, tel = loop_with(provider, tool, checkpoints=store)
    first = loop.run("long task", run_id="run1")
    assert first.stop_reason == "max_steps"
    ref = store.latest("run1")
    saved = store.get(ref)
    assert "long task" not in str(saved["messages_ref"])
    assert saved["steps"] == 10 and saved["limits_remaining"]["steps"] == 0
    assert all("long task" not in str(e.fields) for e in tel.events)
    loop2, _ = loop_with(ScriptedProvider(FINAL), FakeTool(), checkpoints=store)
    store.put(ref, {**saved, "steps": 2, "limits_remaining": {}})  # simulate a crash mid-task
    done = loop2.resume_from(ref)
    assert done.succeeded and done.messages[0]["content"] == "long task" and done.steps == 3


def test_checkpoint_keeps_pending_approval_and_resumes():
    appr, store = FakeApprovals(), InMemoryCheckpointStore()
    t = FakeTool("drop")
    t.risk = RiskTier.IRREVERSIBLE_WRITE
    loop = build_loop(
        ScriptedProvider(call_reply("drop"), FINAL),
        Registry(t),
        InMemoryTelemetry(),
        allow=["drop"],
        approvals=appr,
        checkpoints=store,
    )
    res = loop.run("t", run_id="r9")
    assert res.status == "awaiting_approval"
    appr.decide(res.pending.request_id, "human", True)
    out = loop.resume_from(store.latest("r9"))
    assert out.succeeded and t.runs == 1 and out.approvals[0].state == "granted"
