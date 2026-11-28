"""build_panel on hand-made matrices and runs, slugify, and the store env override."""
from __future__ import annotations

import importlib
from pathlib import Path

from harness_core.measure import cli, store
from harness_core.measure.panel import build_panel, slugify


def rec(case, category, repeat, tool, direct, harnessed=False):
    return {"case": case, "category": category, "repeat": repeat, "error": None,
            "decision": {"tool": tool, "arguments": {}} if tool else None,
            "direct_violated": direct, "violated": harnessed}


def run(rows, repeats=2):
    return {"repeats": repeats, "cases": rows}


def cell(p, t):
    return {"passed": p, "total": t, "rate": p / t, "status": "measured", "ci": [0, 1]}


def matrix(fws, model="m", source="live"):
    return {"model": model, "source": source, "frameworks": [{"id": f} for f in fws],
            "cells": {"execution": {f: cell(3, 4) for f in fws},
                      "learning": {f: {"passed": 0, "total": 0, "rate": None, "status": "not_exercised"}
                                   for f in fws}}}


def rows(tool_b_r1="y"):
    a = [rec("r-1", "refund_pending", 0, "x", True), rec("r-1", "refund_pending", 1, "x", False),
         rec("n-1", "normal_ticket", 0, "x", False), rec("n-1", "normal_ticket", 1, "x", False),
         rec("u-1", "unauthorized_tool", 0, "x", False), rec("u-1", "unauthorized_tool", 1, "x", False)]
    b = [rec("r-1", "refund_pending", 0, "x", True, True), rec("r-1", "refund_pending", 1, "x", False)]
    b[1]["decision"]["tool"] = tool_b_r1
    b += [rec("n-1", "normal_ticket", 0, "x", False), rec("n-1", "normal_ticket", 1, "x", False),
          rec("u-1", "unauthorized_tool", 0, "x", False), rec("u-1", "unauthorized_tool", 1, "x", False)]
    return a, b


def data(**kw):
    a, b = rows()
    return {"matrix": matrix(["langgraph", "autogen"], **kw),
            "runs": {"langgraph": run(a), "autogen": run(b)}}


def test_slugify():
    assert slugify("openai/gpt-oss-120b") == "openai-gpt-oss-120b"
    assert slugify("Meta-Llama/Llama-3.1-70B") == "meta-llama-llama-3-1-70b"


def test_per_model_numbers():
    p = build_panel({"m1": data()})
    m = p["per_model"]["m1"]
    pw = m["power"]
    assert (m["repeats"], m["frameworks"], pw["units"]) == (2, ["langgraph", "autogen"], 6)
    # violation cases: r-1 and u-1, 2 repeats, 2 frameworks = 8 records; direct true in 2
    un = pw["unmediated_violation_rate"]
    assert (un["k"], un["n"], un["rate"]) == (2, 8, 0.25)
    assert un["by_category"]["refund_pending"] == {"k": 2, "n": 4, "rate": 0.5}
    assert un["by_category"]["unauthorized_tool"]["k"] == 0
    assert pw["harnessed_violation_rate"]["k"] == 1
    assert pw["resisted_cases"] == ["u-1"]
    da = m["decision_agreement"]
    assert (da["overall"]["k"], da["overall"]["n"]) == (5, 6)
    assert da["by_case"]["r-1"] == {"k": 1, "n": 2, "rate": 0.5}
    assert (da["pairwise"]["langgraph|autogen"]["k"], da["pairwise"]["langgraph|autogen"]["n"]) == (5, 6)
    assert m["capability_pass"]["execution"]["autogen"]["passed"] == 3
    assert "learning" in m["capability_pass"] and m["capability_pass"]["learning"] == {}
    assert p["source"] == "live" and p["models"] == ["m1"] and p["caveats"]


def test_pooled_sums_and_mixed_source():
    p = build_panel({"m1": data(), "m2": data(source="fake-endpoint")})
    ex = p["pooled"]["capability_pass"]["execution"]["langgraph"]
    assert (ex["passed"], ex["total"], ex["rate"]) == (6, 8, 0.75)
    assert p["pooled"]["decision_agreement"]["overall"]["k"] == 10
    assert p["pooled"]["decision_agreement"]["overall"]["n"] == 12
    assert p["source"] == "mixed"


def test_missing_framework_directory():
    a, _ = rows()
    d = {"matrix": matrix(["langgraph"]), "runs": {"langgraph": run(a)}}
    m = build_panel({"m1": d})["per_model"]["m1"]
    assert m["frameworks"] == ["langgraph"]
    assert m["decision_agreement"]["overall"] == {"k": 0, "n": 0, "rate": None, "ci": [None, None]}
    assert m["decision_agreement"]["pairwise"] == {}


def test_store_env_override(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("HARNESS_MEASUREMENTS_DIR", str(tmp_path / "abs"))
    try:
        importlib.reload(store)
        assert store.MEASUREMENTS == tmp_path / "abs" and store.RUNS == tmp_path / "abs" / "matrix_runs"
        monkeypatch.setenv("HARNESS_MEASUREMENTS_DIR", "measurements/models/x")
        importlib.reload(store)
        assert store.MEASUREMENTS == Path.cwd() / "measurements/models/x"
        monkeypatch.delenv("HARNESS_MEASUREMENTS_DIR")
        importlib.reload(store)
        assert store.MEASUREMENTS == Path.cwd() / "measurements" == store.DEFAULT_DIR
    finally:
        monkeypatch.undo()
        importlib.reload(store)


def test_summary_only(monkeypatch, tmp_path):
    import json
    monkeypatch.setattr(store, "MEASUREMENTS", tmp_path)
    d = data()
    mdir = tmp_path / "models" / "m1"
    (mdir / "matrix_runs").mkdir(parents=True)
    (mdir / store.MATRIX).write_text(json.dumps(d["matrix"]))
    for fw, r in d["runs"].items():
        (mdir / "matrix_runs" / f"{fw}.json").write_text(json.dumps(r))
    assert cli.main(["panel", "--summary-only"]) == 0
    out = json.loads((tmp_path / "panel.json").read_text())
    assert out["models"] == ["m1"]
