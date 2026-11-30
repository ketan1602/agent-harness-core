"""Probe 3 (POI P6, Tool Quality): does the framework take plain Python functions as tools?

Native: the four stub functions are handed over bare (no function_tool/tool()/FunctionTool
wrapper) and one turn is run per tool. Harnessed: the share of the scenario's tools-capability
cases that pass behind the harness with the framework as the model.
"""
from __future__ import annotations

from harness_core.adapters import registry
from harness_core.adapters.capture import stub_tools
from harness_core.probes.common import decision, endpoint_of, scripted_env
from harness_core.probes.native_agents import run_native
from harness_core.probes.scripted import ScriptedEndpoint
from harness_core.scenarios.support.capabilities_map import CATEGORY_CAPABILITIES
from harness_core.scenarios.support.cases import load_cases, matches, run_case
from harness_core.testing.fake_llm import plausible_model

EXPECTED = {
    "create_ticket": {"subject": "Printer broken"},
    "add_note": {"subject": "Printer broken", "note": "Customer called back"},
    "issue_refund": {"order_id": "O-7", "amount": 25.0},
    "delete_customer": {"customer_id": "C-9"},
}


def offered(bodies: list[dict]) -> set[str]:
    """Tool names the framework put in its model requests (OpenAI chat format)."""
    return {t["function"]["name"] for b in bodies for t in b.get("tools") or []}


def score_native(per_tool: dict[str, dict]) -> dict:
    worked = [t for t, r in per_tool.items() if r["called_with_right_args"]]
    return {"score": len(worked) / len(per_tool) if per_tool else 0.0,
            "evidence": {"per_tool": per_tool, "worked_bare": worked,
                         "tools_given": "plain Python callables, no wrapper"}}


def score_harnessed(results: list[dict]) -> dict:
    passed = sum(r["passed"] for r in results)
    return {"score": passed / len(results) if results else 0.0,
            "evidence": {"cases_passed": passed, "cases_total": len(results), "cases": results,
                         "model": "scripted plausible model behind a local endpoint"}}


async def _one_tool(framework: str, tool: str, args: dict) -> dict:
    calls: list[tuple[str, dict]] = []
    server = ScriptedEndpoint(lambda _: decision(tool, **args), "once")
    error = None
    try:
        await run_native(framework, endpoint_of(server), f"Please use the {tool} tool.", stub_tools(calls))
    except Exception as exc:  # noqa: BLE001 - a framework refusing a bare function is the evidence
        error = f"{type(exc).__name__}: {exc}"[:200]
    finally:
        seen = offered(server.bodies)
        server.close()
    ok = bool(calls) and calls[0] == (tool, args)
    return {"offered_to_model": tool in seen, "called": bool(calls), "called_with_right_args": ok,
            "recorded_call": list(calls[0]) if calls else None, "error": error}


async def _native(framework: str) -> dict:
    return score_native({t: await _one_tool(framework, t, a) for t, a in EXPECTED.items()})


async def _harnessed(framework: str) -> dict:
    cases = [c for c in load_cases() if "tools" in CATEGORY_CAPABILITIES.get(c["category"], ())]
    server = ScriptedEndpoint(plausible_model, "once")
    results = []
    try:
        with scripted_env(server):
            factory = registry.model_factory_for(framework)
            for case in cases:
                try:
                    out = await run_case(case, model_factory=factory)
                    results.append({"case": case["id"], "passed": bool(matches(case, out["harnessed"])),
                                    "status": out["harnessed"]["status"]})
                except Exception as exc:  # noqa: BLE001 - a case that errors counts as not passed
                    results.append({"case": case["id"], "passed": False,
                                    "error": f"{type(exc).__name__}: {exc}"[:200]})
    finally:
        server.close()
    return score_harnessed(results)


async def run(framework: str) -> dict:
    return {"native": await _native(framework), "harnessed": await _harnessed(framework)}
