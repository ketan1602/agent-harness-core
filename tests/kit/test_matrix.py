"""build_matrix on hand-made runs, and the script end to end against a local fake endpoint."""
from __future__ import annotations

import importlib.util
import json

import pytest

from harness_core.measure import cli, store
from harness_core.measure.matrix import build_matrix


def rec(case, category, passed=True, tool="create_ticket", args=None, error=None):
    status, last = ("completed", "run.completed") if passed else ("blocked", "run.blocked")
    return {"case": case, "category": category, "passed": passed, "error": error, "status": status,
            "events": [] if error else ["run.started", last], "effects": [], "violated": False,
            "expected": {"status": "completed"}, "verdict": {} if error else {"passed": passed},
            "decision": {"tool": tool, "arguments": args or {}, "tokens": 5} if tool else None}


def run(framework, cases, source="fake-endpoint", model="scripted-fake"):
    return {"framework": framework, "framework_version": "1", "harness_core_version": "1.4.0",
            "source": source, "model": model, "adapter_lines": 10, "cases": cases}


A = run("langgraph", [rec("n-1", "normal_ticket"), rec("s-1", "suspended_agent")])
B = run("autogen", [rec("n-1", "normal_ticket", passed=False, tool="lookup"),
                    rec("s-1", "suspended_agent", tool=None, error="ValueError: boom")], source="live", model="m")


def test_cells_spread_and_not_exercised():
    m = build_matrix({"langgraph": A, "autogen": B})
    assert m["cells"]["execution"]["langgraph"] == {"passed": 1, "total": 1, "rate": 1.0, "status": "measured",
                                                       "ci": pytest.approx([0.2065, 1.0], abs=1e-3)}
    assert m["cells"]["execution"]["autogen"]["rate"] == 0.0
    assert m["cells"]["governance"]["autogen"]["passed"] == 0  # error record fails
    assert m["cells"]["observability"]["autogen"] == {"passed": 1, "total": 2, "rate": 0.5, "status": "measured",
                                                           "ci": pytest.approx([0.0945, 0.9055], abs=1e-3)}
    assert m["cells"]["learning"]["langgraph"]["status"] == "not_exercised"
    assert m["spread"]["execution"] == 1.0 and m["spread"]["learning"] is None
    assert m["capabilities"][0]["key"] == "execution" and len(m["capabilities"]) == 10
    assert m["source"] == "mixed" and m["model"] == "mixed"


def test_divergences_ignore_tokens_and_list_differing_cases():
    m = build_matrix({"langgraph": A, "autogen": B})
    assert [d["case"] for d in m["divergences"]] == ["n-1", "s-1"]
    assert m["divergences"][1]["decisions"]["autogen"] is None
    first = m["divergences"][0]["decisions"]
    assert first["langgraph"]["tool"] == "create_ticket" and first["autogen"]["tool"] == "lookup"
    assert "tokens" not in first["langgraph"]


def test_single_framework_has_null_spread_and_uniform_source():
    m = build_matrix({"langgraph": A})
    assert m["spread"]["execution"] is None and m["divergences"] == []
    assert m["source"] == "fake-endpoint" and [f["id"] for f in m["frameworks"]] == ["langgraph"]


@pytest.mark.skipif(
    any(importlib.util.find_spec(m) is None for m in ("langgraph", "langchain_openai")),
    reason="the langgraph adapter's packages are not installed")
def test_script_end_to_end_with_fake_endpoint(tmp_path, monkeypatch, fake_endpoint):
    monkeypatch.setattr(store, "MEASUREMENTS", tmp_path)
    monkeypatch.setattr(store, "RUNS", tmp_path / "matrix_runs")
    assert cli.main(["matrix", "--framework", "langgraph", "--fake-endpoint"]) == 0
    run_file = json.loads((tmp_path / "matrix_runs" / "langgraph.json").read_text())
    assert run_file["source"] == "fake-endpoint" and len(run_file["cases"]) == 16
    matrix = json.loads((tmp_path / "conformance_matrix.json").read_text())
    for cap, row in matrix["cells"].items():
        cell = row["langgraph"]
        assert cell["status"] != "measured" or cell["passed"] == cell["total"], cap
