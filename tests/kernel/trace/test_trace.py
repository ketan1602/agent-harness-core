import json

import pytest

from harness_core.kernel.contracts import TraceEvent
from harness_core.kernel.loop import build_loop
from harness_core.kernel.trace import ContentRecorder, JsonlTraceWriter, read_trace, replay
from tests.kernel.loop.helpers import FINAL, FakeTool, Registry, ScriptedProvider, call_reply


def run_traced(path, **kw):
    loop = build_loop(
        ScriptedProvider(call_reply(args={"q": "SECRET-PROMPT-TEXT"}), FINAL),
        Registry(FakeTool(content="REPLY-BODY")),
        JsonlTraceWriter(path),
        allow=["echo"],
        **kw,
    )
    return loop.run("PROMPT-BODY", run_id="run-1")


def test_run_reconstructable_from_trace(tmp_path):
    p = tmp_path / "t.jsonl"
    res = run_traced(p)
    t = replay(read_trace(p))
    assert t.run_id == "run-1" and t.status == "completed" and t.stop_reason == "no_tool_calls"
    assert t.steps == res.steps
    assert [(c.name, c.decision, c.result_status, c.attempts) for c in t.calls] == [
        ("echo", "allow", "ok", 1)
    ]
    assert len(t.calls[0].args_hash) == 16 and t.calls[0].result_hash


def test_trace_has_no_content_and_monotonic_seq(tmp_path):
    p = tmp_path / "t.jsonl"
    run_traced(p)
    raw = p.read_text()
    for needle in ("SECRET-PROMPT-TEXT", "REPLY-BODY", "PROMPT-BODY", "done"):
        assert needle not in raw
    rows = [json.loads(line) for line in raw.splitlines()]
    assert [r["seq"] for r in rows] == list(range(len(rows)))
    assert {r["schema_version"] for r in rows} == {1} and all("ts" in r for r in rows)


def test_trace_fields_never_carry_content_keys(tmp_path):
    p = tmp_path / "t.jsonl"
    run_traced(p)
    forbidden = {"content", "message", "messages", "prompt", "reply", "text", "output"}
    for row in (json.loads(line) for line in p.read_text().splitlines()):
        assert forbidden.isdisjoint(row["fields"])


def test_trace_append_only(tmp_path):
    p = tmp_path / "t.jsonl"
    run_traced(p)
    first = p.read_text()
    w = JsonlTraceWriter(p)
    w.emit(TraceEvent(run_id="other", seq=0, ts=1.0, kind="x"))
    assert p.read_text().startswith(first)
    with pytest.raises(ValueError):
        w.emit(TraceEvent(run_id="other", seq=0, ts=2.0, kind="x"))


def test_content_recorder_off_by_default(tmp_path, monkeypatch):
    monkeypatch.delenv("HARNESS_DEV_CONTENT", raising=False)
    with pytest.raises(RuntimeError, match="HARNESS_DEV_CONTENT"):
        ContentRecorder(tmp_path / "c.jsonl")
    monkeypatch.setenv("HARNESS_DEV_CONTENT", "1")
    run_traced(tmp_path / "t.jsonl", content=ContentRecorder(tmp_path / "c.jsonl"))
    assert "PROMPT-BODY" in (tmp_path / "c.jsonl").read_text()
    assert "PROMPT-BODY" not in (tmp_path / "t.jsonl").read_text()


def test_content_recorder_refuses_other_flag_values(tmp_path, monkeypatch):
    monkeypatch.setenv("HARNESS_DEV_CONTENT", "true")
    with pytest.raises(RuntimeError):
        ContentRecorder(tmp_path / "c.jsonl")
