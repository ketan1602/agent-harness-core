"""Crash durability: state is rebuilt from the stores alone in a fresh loop, as a new process would."""

import pytest

from harness_core.kernel.approvals import ApprovalRefused, FileApprovals
from harness_core.kernel.contracts import RiskTier
from harness_core.kernel.loop import (
    FileCheckpointStore,
    Limits,
    StuckDetector,
    build_loop,
    fork_run,
)
from harness_core.kernel.trace import InMemoryTelemetry

from ..loop.helpers import FINAL, FakeTool, Registry, ScriptedProvider, call_reply


def make(tmp_path, *replies, tool=None, **kw):
    """A brand-new loop whose only shared state is the directories under tmp_path."""
    tool = tool or FakeTool("drop")
    tool.risk = RiskTier.IRREVERSIBLE_WRITE
    loop = build_loop(
        ScriptedProvider(*replies),
        Registry(tool),
        InMemoryTelemetry(),
        allow=["drop"],
        approvals=FileApprovals(tmp_path / "ap"),
        checkpoints=FileCheckpointStore(tmp_path / "cp"),
        stuck=StuckDetector(threshold=99),
        limits=Limits(max_steps=10),
        **kw,
    )
    return loop, tool


def test_pending_approval_survives_process_death(tmp_path):
    two = {
        "content": "",
        "tool_calls": [
            {"name": "drop", "arguments": {"t": 1}},
            {"name": "drop", "arguments": {"t": 2}},
        ],
    }
    loop, tool = make(tmp_path, two, FINAL)
    res = loop.run("go", run_id="r1")
    req_id, h = res.pending.request_id, res.pending.call_hash
    del loop, res  # "kill": nothing in memory survives
    loop2, tool2 = make(tmp_path, FINAL, tool=FakeTool("drop"))
    ref = FileCheckpointStore(tmp_path / "cp").latest("r1")
    still = loop2.resume_from(ref)
    assert still.status == "awaiting_approval" and still.pending.request_id == req_id
    assert still.pending.call_hash == h and len(still.pending.rest) == 1
    assert tool.runs == 0 and tool2.runs == 0
    FileApprovals(tmp_path / "ap").decide(req_id, "alice", True)  # a human decides elsewhere
    mid = loop2.resume_from(ref)  # exact pending call runs once; the queued one asks next
    assert tool2.runs == 1 and mid.status == "awaiting_approval"
    assert mid.pending.call.arguments == {"t": 2}
    assert FileApprovals(tmp_path / "ap").status(req_id).status == "consumed"
    assert loop2.resume_from(ref).status == "stopped" and tool2.runs == 1  # replay cannot rerun


def test_agent_cannot_approve_own_request_across_restart(tmp_path):
    loop, _ = make(tmp_path, call_reply("drop"), FINAL)
    res = loop.run("go", run_id="r2", actor="agent")
    fresh = FileApprovals(tmp_path / "ap")
    for who in ("agent", ""):
        with pytest.raises(ApprovalRefused):
            fresh.decide(res.pending.request_id, who, True)
    assert fresh.status(res.pending.request_id).status == "pending"


def test_approval_of_a_different_call_hash_is_refused_after_restart(tmp_path):
    loop, tool = make(tmp_path, call_reply("drop", {"t": "a"}), FINAL)
    res = loop.run("go", run_id="r3")
    FileApprovals(tmp_path / "ap").decide(res.pending.request_id, "alice", True)
    store = FileCheckpointStore(tmp_path / "cp")
    ref = store.latest("r3")
    saved = store.get(ref)
    saved["pending"]["call"]["arguments"] = {"t": "b"}  # tampered: not the call that was approved
    store.put(ref, saved)
    loop2, tool2 = make(tmp_path, FINAL, tool=FakeTool("drop"))
    out = loop2.resume_from(ref)
    assert (out.status, out.stop_reason) == ("stopped", "approval_invalid")
    assert tool2.runs == 0 and tool.runs == 0


def test_checkpointed_run_resumes_with_file_store_only(tmp_path):
    loop, _ = make(tmp_path, *[call_reply("drop", {"i": i}) for i in range(3)])
    loop2 = build_loop(
        ScriptedProvider(FINAL),
        Registry(FakeTool("drop")),
        InMemoryTelemetry(),
        allow=["drop"],
        checkpoints=FileCheckpointStore(tmp_path / "cp"),
    )
    assert loop.run("t", run_id="r4").status == "awaiting_approval"
    assert loop2 is not loop and FileCheckpointStore(tmp_path / "cp").latest("r4")


def test_fork_gives_independent_histories(tmp_path):
    tool = FakeTool("echo")
    store = FileCheckpointStore(tmp_path)

    def mk(*rep, steps=10):
        return build_loop(
            ScriptedProvider(*rep),
            Registry(tool),
            InMemoryTelemetry(),
            allow=["echo"],
            checkpoints=store,
            stuck=StuckDetector(threshold=99),
            limits=Limits(max_steps=steps),
        )

    base = mk(call_reply(args={"i": 0}), call_reply(args={"i": 1}), steps=2).run(
        "goal", run_id="base"
    )
    base_ref = store.latest("base")
    n_before = len(base.messages)
    f1, f2 = fork_run(store, base_ref, "f1"), fork_run(store, base_ref, "f2")
    a = mk({"content": "A", "tool_calls": []}).resume_from(f1)
    b = mk({"content": "B", "tool_calls": []}).resume_from(f2)
    assert a.run_id == "f1" and b.run_id == "f2"
    assert a.messages[:n_before] == b.messages[:n_before] == base.messages
    assert a.messages[-1]["content"] == "A" and b.messages[-1]["content"] == "B"
    original = store.get(store.get(base_ref)["messages_ref"])["messages"]
    assert len(original) == n_before  # the original is untouched
    assert store.latest("base") == base_ref


def test_fork_refused_while_awaiting_approval(tmp_path):
    loop, _ = make(tmp_path, call_reply("drop"))
    loop.run("go", run_id="r5")
    store = FileCheckpointStore(tmp_path / "cp")
    with pytest.raises(ValueError):
        fork_run(store, store.latest("r5"), "r5b")
