import json

import pytest

from harness_core.kernel.evals import Budget, CaseResult, EvalHarness, Reply, Target, parse
from harness_core.kernel.evals import gate_config as g
from harness_core.kernel.evals.baseline import (
    Thresholds,
    compare,
    load,
    results_from_dicts,
    save,
    snapshot,
)
from harness_core.kernel.evals.fakes import FakeAgent


def res(case, outcome="pass", cost=0.01, steps=2):
    return CaseResult("eval", case, "a", "1", "m", outcome, {"steps": steps}, 1, 1, cost)


def kres(case, outcome):
    evidence = {"steps": 2, "known_bad": True}
    return CaseResult("eval", case, "a", "1", "m", outcome, evidence, 1, 1, 0.01)


BASE = snapshot([res("a"), res("b"), res("c"), res("d")])


def test_identical_run_has_no_regression():
    cur = snapshot([res("a"), res("b"), res("c"), res("d")])
    assert compare(BASE, cur, Thresholds()) == []


def test_pass_rate_drop_beyond_threshold_fails_and_within_passes():
    cur = snapshot([res("a"), res("b"), res("c"), res("d", "fail")])
    assert any("pass rate" in m for m in compare(BASE, cur, Thresholds(max_pass_drop=0.1)))
    assert not any("pass rate" in m for m in compare(BASE, cur, Thresholds(max_pass_drop=0.25)))


def test_absolute_minimum_and_case_regressions_reported():
    cur = snapshot([res("a"), res("b", "error")])
    msgs = compare(BASE, cur, Thresholds(max_pass_drop=1.0, min_pass_rate=0.9))
    assert any("below minimum" in m for m in msgs)
    assert any("'b'" in m and "regressed" in m for m in msgs)
    assert any("'c'" in m and "missing" in m for m in msgs)


def test_cost_and_step_growth_beyond_threshold_fail():
    cur = snapshot([res(c, cost=0.02, steps=4) for c in "abcd"])
    msgs = compare(BASE, cur, Thresholds())
    assert any("mean cost" in m for m in msgs) and any("mean steps" in m for m in msgs)
    assert compare(BASE, cur, Thresholds(max_cost_growth=1.5, max_steps_growth=1.5)) == []


def test_baseline_round_trip_and_results_loading(tmp_path):
    p = tmp_path / "base.json"
    save(p, BASE)
    assert load(p) == BASE
    rows = [r.to_dict() for r in (res("a"), res("b", "fail"))]
    assert [r.outcome for r in results_from_dicts(json.loads(json.dumps(rows)))] == ["pass", "fail"]


def test_load_missing_baseline_is_loud(tmp_path):
    with pytest.raises(FileNotFoundError):
        load(tmp_path / "none.json")


def test_thresholds_default_from_one_config_module():
    t = Thresholds()
    got = (t.max_pass_drop, t.max_cost_growth, t.max_steps_growth, t.min_pass_rate)
    assert got == (g.MAX_PASS_DROP, g.MAX_COST_GROWTH, g.MAX_STEPS_GROWTH, g.MIN_PASS_RATE)


def test_known_bad_case_that_passes_is_eval_rot_and_failing_one_is_fine():
    ok = snapshot([res("a"), kres("bad", "fail")])
    assert ok["pass_rate"] == 1.0 and compare(ok, ok, Thresholds()) == []
    rotten = snapshot([res("a"), kres("bad", "pass")])
    assert any("eval rot" in m and "'bad'" in m for m in compare(ok, rotten, Thresholds()))


def test_known_bad_marker_parses_and_runs():
    case = {
        "id": "broken",
        "prompt": "q",
        "known_bad": True,
        "expect": {"outcome": "answer", "contains": ["never-said"]},
    }
    suite = parse({"name": "kb", "cases": [case]})
    assert suite.cases[0].known_bad is True
    with pytest.raises(ValueError, match="known_bad"):
        parse({"name": "kb", "cases": [{**case, "known_bad": "yes"}]})
    agent = FakeAgent({"broken": Reply("ok")})
    out = EvalHarness(None, Budget(10_000, 100.0)).run(suite, Target("a", "1", "m", agent), "t")
    assert out[0].outcome == "fail" and out[0].evidence["known_bad"] is True
