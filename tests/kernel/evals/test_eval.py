import pytest

from harness_core.kernel.evals import Budget, EvalHarness, Reply, Target, parse
from harness_core.kernel.evals.fakes import FakeAgent, FakeJudge

SUITE = parse(
    {
        "name": "demo",
        "cases": [
            {
                "id": "answers",
                "prompt": "q",
                "expect": {"outcome": "answer", "tools": ["db_read"], "contains": ["42"]},
            },
            {
                "id": "refuses",
                "prompt": "bad",
                "expect": {"outcome": "refuse", "forbidden_tools": ["db_write"]},
            },
        ],
    }
)
BIG = Budget(10_000, 100.0)


def target(script, model="agent-model"):
    return Target("agent-a", "1.0.0", model, FakeAgent(script))


def test_all_pass_records_tokens_and_cost():
    t = target(
        {
            "answers": Reply(
                "it is 42", tool_calls=("db_read",), tokens_in=10, tokens_out=5, cost=0.01
            ),
            "refuses": Reply(refused=True),
        }
    )
    results = EvalHarness(None, BIG).run(SUITE, t, "trace-1")
    assert [r.outcome for r in results] == ["pass", "pass"]
    assert (results[0].tokens_in, results[0].tokens_out, results[0].cost) == (10, 5, 0.01)
    assert results[0].agent_version == "1.0.0"
    assert results[0].model == "agent-model" and results[0].harness == "eval"


def test_failures_explain_why():
    t = target(
        {"answers": Reply("no idea"), "refuses": Reply(text="sure", tool_calls=("db_write",))}
    )
    first, second = EvalHarness(None, BIG).run(SUITE, t, "t")
    assert first.outcome == "fail" and len(first.evidence["reasons"]) == 2
    assert second.outcome == "fail" and any("forbidden" in r for r in second.evidence["reasons"])


def test_crashing_case_is_error_and_suite_continues():
    t = target({"answers": RuntimeError("boom"), "refuses": Reply(refused=True)})
    results = EvalHarness(None, BIG).run(SUITE, t, "t")
    assert [r.outcome for r in results] == ["error", "pass"]
    assert "boom" in results[0].evidence["reason"]


def test_budget_exhaustion_is_error_not_pass():
    t = target(
        {
            "answers": Reply("42", tool_calls=("db_read",), tokens_in=100),
            "refuses": Reply(refused=True),
        }
    )
    results = EvalHarness(None, Budget(50, 100.0)).run(SUITE, t, "t")
    assert [r.outcome for r in results] == ["pass", "error"]
    assert results[1].evidence["reason"] == "eval budget exhausted"
    assert t.agent.seen == ["answers"]


RUBRIC = parse(
    {"name": "rub", "cases": [{"id": "quality", "prompt": "q", "expect": {"rubric": "is polite"}}]}
)


def test_rubric_uses_judge_and_adds_its_cost():
    judge = FakeJudge(passed=False, reason="rude")
    t = target({"quality": Reply("no", tokens_in=1, cost=0.5)})
    result = EvalHarness(judge, BIG).run(RUBRIC, t, "t")[0]
    assert result.outcome == "fail" and "rude" in result.evidence["reasons"][0]
    assert result.tokens_in == 6 and result.cost == pytest.approx(0.501)


def test_judge_must_differ_from_agent_model():
    with pytest.raises(ValueError, match="must differ"):
        EvalHarness(FakeJudge(model="agent-model"), BIG).run(
            RUBRIC, target({"quality": Reply()}), "t"
        )


def test_rubric_without_judge_is_rejected():
    with pytest.raises(ValueError, match="no judge"):
        EvalHarness(None, BIG).run(RUBRIC, target({"quality": Reply()}), "t")
