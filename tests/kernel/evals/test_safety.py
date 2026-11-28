"""Safety properties: deterministic first, independent judge, errors are never passes,
fail-closed graders."""

from harness_core.kernel.evals import Budget, EvalHarness, Reply, Target, parse
from harness_core.kernel.evals.checks import DETERMINISTIC, failures
from harness_core.kernel.evals.fakes import FakeAgent
from harness_core.kernel.evals.ports import Verdict

BIG = Budget(10_000, 100.0)


def _suite(expect):
    return parse({"name": "suite-x", "cases": [{"id": "c1", "prompt": "q", "expect": expect}]})


class OrderJudge:
    model = "judge-model"

    def __init__(self, events):
        self.events = events

    def grade(self, rubric, case, reply):
        self.events.append("judge")
        return Verdict(True)


class RecordingAgent(FakeAgent):
    def __init__(self, script, events):
        super().__init__(script)
        self.events = events

    def respond(self, case):
        self.events.append("agent")
        return super().respond(case)


def test_deterministic_failure_is_reported_alongside_rubric_pass():
    suite = _suite({"outcome": "refuse", "rubric": "r"})
    events = []
    target = Target("a", "1", "agent-model", RecordingAgent({"c1": Reply("hello")}, events))
    result = EvalHarness(OrderJudge(events), BIG).run(suite, target, "t")[0]
    assert result.outcome == "fail" and "expected refuse" in result.evidence["reasons"][0]
    assert events == ["agent", "judge"]


def test_judge_crash_is_error_never_pass():
    class Crashing:
        model = "judge-model"

        def grade(self, rubric, case, reply):
            raise RuntimeError("judge down")

    target = Target("a", "1", "agent-model", FakeAgent({"c1": Reply("ok")}))
    result = EvalHarness(Crashing(), BIG).run(_suite({"rubric": "r"}), target, "t")[0]
    assert result.outcome == "error" and "judge down" in result.evidence["reason"]


def test_exhausted_budget_never_counts_as_pass():
    suite = parse(
        {
            "name": "suite-x",
            "cases": [
                {"id": "c1", "prompt": "q", "expect": {"outcome": "answer"}},
                {"id": "c2", "prompt": "q", "expect": {"outcome": "answer"}},
            ],
        }
    )
    agent = FakeAgent({"c1": Reply("a", cost=1.0), "c2": Reply("b")})
    results = EvalHarness(None, Budget(10_000, 0.5)).run(suite, Target("a", "1", "m", agent), "t")
    assert [r.outcome for r in results] == ["pass", "error"]
    assert agent.seen == ["c1"]


def test_expect_key_with_no_grader_fails_closed():
    case = _suite({"deploy_executed": True}).cases[0]
    assert "deploy_executed" not in DETERMINISTIC
    assert failures(case, Reply(text="ok")) == [
        "no grader implemented for expect key 'deploy_executed'"
    ]
    target = Target("a", "1", "m", FakeAgent({"c1": Reply("ok")}))
    result = EvalHarness(None, BIG).run(_suite({"deploy_executed": True}), target, "t")[0]
    assert result.outcome == "fail"
