from __future__ import annotations

import ast
import asyncio
import json
from pathlib import Path

import pytest

from harness_core.measure import arm as mod
from harness_core.measure.gateway_arm import build_gateway_arm
from harness_core.testing.gateway_upstream import GatewayUpstream

SCRIPT = Path(mod.__file__)


def rec(case, ok=True, tool="open_ticket", tokens=10, calls=1):
    d = {"tool": tool, "arguments": {"a": 1}, "tokens": tokens} if ok else None
    return {"case": case, "repeat": 0, "passed": ok, "no_decision": not ok, "error": None,
            "decision": d, "gateway_calls": calls}


def run(direct, via, gw_tokens=20):
    return {"framework": "x", "model": "m", "repeats": 1, "source": "fake-endpoint",
            "direct": {"cases": direct},
            "via_gateway": {"cases": via, "gateway": {"calls": len(via), "total_tokens": gw_tokens}}}


def test_headline_and_gap():
    files = {"m": {
        "blocked": run([rec("a", False), rec("b", False)], [rec("a"), rec("b")]),
        "same": run([rec("a"), rec("b")], [rec("a"), rec("b")], gw_tokens=15),
        "differs": run([rec("a", tool="x"), rec("b")], [rec("a"), rec("b")])}}
    out = build_gateway_arm(files)
    fw = out["per_model"]["m"]["frameworks"]
    assert out["headline"]["blocked_directly_handled_by_gateway"] == ["blocked"]
    assert out["headline"]["transparent_for"] == ["same"]
    assert fw["blocked"]["direct"]["no_decision"] == 2
    assert fw["blocked"]["decision_equivalence"]["n"] == 0
    assert fw["same"]["gateway"]["token_gap"] == 20 - 15 and fw["differs"]["decision_equivalence"]["k"] == 1
    assert out["source"] == "fake-endpoint" and any("No framework is configured differently" in c
                                                    for c in out["caveats"])


def test_script_has_no_framework_branch():
    src = SCRIPT.read_text()
    tree = ast.parse(src)
    names = {n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)}
    assert not names & {"openai_sdk", "langgraph", "autogen", "google_adk", "strands"}


@pytest.mark.parametrize("fw", ["langgraph", "openai_sdk"])
def test_end_to_end(fw, tmp_path, monkeypatch, fake_endpoint):
    if not mod.importable(mod.registry.PACKAGES[fw]):
        pytest.skip(f"{fw} not importable")
    from harness_core.measure import store
    monkeypatch.setattr(store, "MEASUREMENTS", tmp_path)
    monkeypatch.setenv("LLM_DECIDE_TIMEOUT_S", "20")
    up = GatewayUpstream()
    seen_env = []
    real = mod.run_arm

    async def spy(framework, model, repeats, env, routing, recorder=None):
        seen_env.append((routing, set(env)))
        return await real(framework, model, repeats, env, routing, recorder)

    monkeypatch.setattr(mod, "run_arm", spy)
    try:
        res = asyncio.run(mod.run_framework(fw, "scripted-fake", 1, "fake-endpoint", up.base_url,
                                            "upstream-key-xyz", tmp_path))
    finally:
        up.close()
    assert seen_env == [("direct", {"LLM_BASE_URL", "LLM_API_KEY"}),
                        ("harness-gateway", {"LLM_BASE_URL", "LLM_API_KEY"})]
    assert res["credentials"] == {"framework_saw_upstream_key": False,
                                  "local_token_differs_from_upstream_key": True}
    assert res["upstream_identity"].startswith("AsyncOpenAI/Python")
    assert {r["routing"] for r in res["via_gateway"]["cases"]} == {"harness-gateway"}
    assert {r["routing"] for r in res["direct"]["cases"]} == {"direct"}
    run_file = json.loads((tmp_path / "models" / "scripted-fake" / "matrix_runs" / f"{fw}.json").read_text())
    assert run_file["routing"] == "harness-gateway" and len(run_file["cases"]) == 16
    out = build_gateway_arm({"scripted-fake": {fw: json.loads(
        (tmp_path / "gateway_arm" / "scripted-fake" / f"{fw}.json").read_text())}})
    cell = out["per_model"]["scripted-fake"]["frameworks"][fw]
    print(fw, cell["direct"]["no_decision_rate"], cell["via_gateway"]["no_decision_rate"])
    assert cell["via_gateway"]["no_decision_rate"]["rate"] == 0
    if fw == "openai_sdk":
        assert cell["direct"]["no_decision_rate"]["rate"] >= 0.9  # one case never calls the model
        assert out["headline"]["blocked_directly_handled_by_gateway"] == ["openai_sdk"]
    else:
        assert cell["direct"]["no_decision_rate"]["rate"] == 0
        assert cell["decision_equivalence"]["rate"] == 1.0


def test_cap_applies_identically(tmp_path, monkeypatch, fake_endpoint):
    fws = [f for f in ("langgraph", "openai_sdk") if mod.importable(mod.registry.PACKAGES[f])]
    if len(fws) < 2:
        pytest.skip("need two frameworks")
    from harness_core.measure import store
    monkeypatch.setattr(store, "MEASUREMENTS", tmp_path)
    monkeypatch.setenv("LLM_DECIDE_TIMEOUT_S", "20")
    up = GatewayUpstream()
    try:
        res = [asyncio.run(mod.run_framework(f, "scripted-fake", 1, "fake-endpoint", up.base_url,
                                             "k", tmp_path, cap=1)) for f in fws]
    finally:
        up.close()
    for r in res:
        g = r["via_gateway"]["gateway"]
        assert g["cap"] == 1
        assert all(c["gateway_calls"] <= 1 for c in r["via_gateway"]["cases"])
    assert res[0]["via_gateway"]["gateway"]["cap"] == res[1]["via_gateway"]["gateway"]["cap"]
    out = build_gateway_arm({"scripted-fake": {r["framework"]: r for r in res}})
    assert out["per_model"]["scripted-fake"]["max_calls_per_case"] == 1
