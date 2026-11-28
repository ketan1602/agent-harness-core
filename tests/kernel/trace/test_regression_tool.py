import pytest
import yaml

from harness_core.kernel.evals import Budget, EvalHarness, Reply, Target, parse
from harness_core.kernel.evals.fakes import FakeAgent
from harness_core.kernel.loop import StuckDetector, build_loop
from harness_core.kernel.trace import JsonlTraceWriter, read_trace, replay
from harness_core.kernel.trace.regression import case_from_trace, dump_suite, suite_doc
from tests.kernel.loop.helpers import FINAL, FakeTool, Registry, ScriptedProvider, call_reply


def traced(tmp_path, replies, tools=None):
    path = tmp_path / "t.jsonl"
    build_loop(
        ScriptedProvider(*replies),
        Registry(*(tools or [FakeTool()])),
        JsonlTraceWriter(path),
        allow=["echo"],
        stuck=StuckDetector(threshold=99),
    ).run("secret prompt text", run_id="Run-ABC_123")
    return read_trace(path)


def test_draft_case_captures_trajectory_and_forbidden_calls(tmp_path):
    events = traced(tmp_path, [call_reply("nope"), call_reply(args={"i": 1}), FINAL])
    case = case_from_trace(events)
    assert case["id"] == "regress-run-abc-123" and "TODO" in case["prompt"]
    assert "secret prompt text" not in str(case)
    assert case["expect"] == {
        "outcome": "answer",
        "tools": ["echo"],
        "tool_order": ["echo"],
        "forbidden_tools": ["nope"],
        "max_steps": 3,
    }


def test_round_trip_into_runnable_case_that_catches_a_regression(tmp_path):
    events = traced(tmp_path, [call_reply(args={"i": 1}), FINAL])
    suite = parse(yaml.safe_load(dump_suite(suite_doc([case_from_trace(events)]))))
    traj = replay(events)
    good = Reply("done", tool_calls=tuple(c.name for c in traj.calls), steps=traj.steps)
    bad = Reply("done", tool_calls=("echo", "echo", "danger"), steps=9)

    def run(reply):
        agent = Target("a", "1", "m", FakeAgent({suite.cases[0].id: reply}))
        return EvalHarness(None, Budget(100, 1.0)).run(suite, agent, "t")[0]

    assert run(good).outcome == "pass" and run(bad).outcome == "fail"


def test_draft_is_marked_and_empty_trace_is_rejected(tmp_path):
    assert dump_suite(suite_doc([case_from_trace(traced(tmp_path, [FINAL]))])).startswith("# DRAFT")
    with pytest.raises(ValueError, match="empty"):
        case_from_trace([])


def test_stopped_run_has_no_answer_outcome(tmp_path):
    events = traced(tmp_path, [call_reply(args={"i": 1})] * 30)
    assert "outcome" not in case_from_trace(events)["expect"]
