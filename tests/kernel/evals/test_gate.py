import json
import os
import subprocess
import sys

from harness_core.kernel.evals import Budget, CaseResult, EvalHarness, Reply, Target, parse
from harness_core.kernel.evals.baseline import load
from harness_core.kernel.evals.fakes import FakeAgent


def res(case, outcome="pass"):
    return CaseResult("eval", case, "a", "1", "m", outcome, {"steps": 2}, 1, 1, 0.01)


def _gate(tmp_path, rows, *args, env=None):
    results = tmp_path / "r.json"
    results.write_text(json.dumps([r.to_dict() for r in rows]))
    cmd = [sys.executable, "-m", "harness_core.kernel.evals.gate", "--results", str(results)]
    return subprocess.run(
        [*cmd, *args],
        capture_output=True,
        text=True,
        env={**os.environ, **(env or {})},
        check=False,
    )


def test_gate_script_writes_then_compares_baseline(tmp_path):
    base = str(tmp_path / "b.json")
    first = _gate(tmp_path, [res("a"), res("b")], "--baseline", base, "--write-baseline")
    assert first.returncode == 0
    assert _gate(tmp_path, [res("a"), res("b")], "--baseline", base).returncode == 0
    worse = _gate(tmp_path, [res("a"), res("b", "fail")], "--baseline", base)
    assert worse.returncode == 1 and "REGRESSION" in worse.stderr


def test_gate_first_run_records_provisional_baseline_and_second_compares(tmp_path):
    base = tmp_path / "sub" / "b.json"
    first = _gate(tmp_path, [res("a"), res("b")], "--baseline", str(base))
    assert first.returncode == 0 and "NO BASELINE EXISTED" in first.stdout
    saved = load(base)
    assert saved["provisional"] is True and saved["date"] and len(saved["case_set_hash"]) == 64
    second = _gate(tmp_path, [res("a"), res("b")], "--baseline", str(base))
    assert second.returncode == 0 and "PROVISIONAL baseline" in second.stdout
    assert "NO BASELINE" not in second.stdout


def test_gate_regression_and_case_set_changes_fail_and_baseline_is_never_overwritten(tmp_path):
    base = tmp_path / "b.json"
    _gate(tmp_path, [res("a"), res("b")], "--baseline", str(base))
    before = base.read_text()
    assert _gate(tmp_path, [res("a"), res("b", "fail")], "--baseline", str(base)).returncode == 1
    removed = _gate(tmp_path, [res("a")], "--baseline", str(base))
    assert removed.returncode == 1 and "'b' is missing" in removed.stderr
    added = _gate(tmp_path, [res("a"), res("b"), res("c")], "--baseline", str(base))
    assert added.returncode == 1 and "'c' is not in the baseline" in added.stderr
    assert base.read_text() == before


def test_gate_without_results_or_baseline_never_requires_env(tmp_path):
    out = _gate(
        tmp_path,
        [res("a")],
        "--baseline",
        str(tmp_path / "x.json"),
        env={"EVAL_GATE_REQUIRE_BASELINE": "1"},
    )
    assert out.returncode == 0


def test_gate_fails_on_known_bad_rot(tmp_path):
    case = {
        "id": "broken",
        "prompt": "q",
        "known_bad": True,
        "expect": {"outcome": "answer", "contains": ["never-said"]},
    }
    suite = parse({"name": "kb", "cases": [case]})

    def run_kb(reply):
        target = Target("a", "1", "m", FakeAgent({"broken": reply}))
        return EvalHarness(None, Budget(10_000, 100.0)).run(suite, target, "t")

    still_bad = run_kb(Reply("ok"))
    assert _gate(tmp_path, still_bad, "--baseline", str(tmp_path / "b.json")).returncode == 0
    rotten = run_kb(Reply("never-said"))
    assert rotten[0].outcome == "pass"
    out = _gate(tmp_path, rotten, "--baseline", str(tmp_path / "b2.json"))
    assert out.returncode == 1 and "eval rot" in out.stderr
