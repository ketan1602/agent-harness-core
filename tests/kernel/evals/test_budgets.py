from harness_core.kernel.evals import Budget, EvalHarness, Reply, Target, parse
from harness_core.kernel.evals.fakes import FakeAgent

SUITE = parse(
    {
        "name": "budgets",
        "cases": [
            {
                "id": "capped",
                "prompt": "q",
                "expect": {"outcome": "answer", "max_steps": 3, "cost_usd_cap": 0.05},
            }
        ],
    }
)


def run(reply):
    agent = FakeAgent({"capped": reply})
    return EvalHarness(None, Budget(10_000, 100.0)).run(SUITE, Target("a", "1", "m", agent), "t")[0]


def test_budgets_within_cap_pass_and_steps_recorded():
    r = run(Reply("ok", tool_calls=("a", "b"), cost=0.05))
    assert r.outcome == "pass" and r.evidence["steps"] == 2


def test_step_budget_is_an_assertion_explicit_steps_win():
    r = run(Reply("ok", tool_calls=("a",), steps=4))
    assert r.outcome == "fail" and "used 4 steps, budget 3" in r.evidence["reasons"][0]
    assert run(Reply("ok", tool_calls=("a",) * 4)).outcome == "fail"


def test_cost_cap_is_an_assertion():
    r = run(Reply("ok", cost=0.06))
    assert r.outcome == "fail" and "exceeds cap" in r.evidence["reasons"][0]
