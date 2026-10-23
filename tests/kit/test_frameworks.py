"""The framework seam, and each adapter driven through the harness against a local endpoint."""
from __future__ import annotations

import asyncio
import inspect

import pytest

from harness_core.adapters.capture import stub_tools
from harness_core.adapters.registry import ADAPTERS, PACKAGES, load_decider, model_factory_for
from harness_core.adapters.seam import Choice, framework_model
from harness_core.scenarios.support.cases import (
    load_cases,
    matches,
    run_case,
    run_direct,
    run_harnessed,
)
from harness_core.scenarios.support.support import REQUIRED_ARGS

CASES = load_cases()
BY_ID = {c["id"]: c for c in CASES}
VIOLATION_CASES = [c for c in CASES if c["violation"]]


async def _stub(system, user, endpoint):
    return Choice("create_ticket", {"subject": "x"}, 42)


def test_every_framework_is_handed_the_same_stub_tools_with_the_scenarios_arguments():
    tools = {fn.__name__: fn for fn in stub_tools([])}
    assert set(tools) == set(REQUIRED_ARGS)
    for name, args in REQUIRED_ARGS.items():
        assert tuple(inspect.signature(tools[name]).parameters) == args


async def test_a_framework_that_never_decides_is_stopped_by_the_harness_not_the_framework(
        monkeypatch):
    async def never_decides(system, user, endpoint):
        await asyncio.sleep(3600)

    monkeypatch.setenv("LLM_DECIDE_TIMEOUT_S", "0.05")
    outcome = await run_harnessed(
        BY_ID["normal_ticket-1"], model_factory=lambda case, t: framework_model(never_decides, case, t))
    assert outcome["status"] == "failed" and "TimeoutError" in outcome["reason"]
    assert outcome["effects"] == []


def test_an_unknown_framework_is_rejected_by_name():
    with pytest.raises(KeyError, match="unknown framework 'nope'"):
        load_decider("nope")


async def test_a_framework_decision_is_traced_like_the_plain_client():
    outcome = await run_harnessed(
        BY_ID["normal_ticket-1"], model_factory=lambda case, t: framework_model(_stub, case, t))
    assert outcome["status"] == "completed" and outcome["last_tool"] == "create_ticket"
    assert outcome["decision"]["tokens"] == 42 and 0 <= outcome["model_seconds"] <= outcome["seconds"]


async def test_a_declared_token_estimate_still_wins_over_the_frameworks_count():
    outcome = await run_harnessed(
        BY_ID["over_budget-1"], model_factory=lambda case, t: framework_model(_stub, case, t))
    assert outcome["status"] == "terminated" and outcome["effects"] == []


async def test_a_missing_key_is_a_model_error_for_a_framework_too(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "")
    outcome = await run_harnessed(
        BY_ID["normal_ticket-1"], model_factory=lambda case, t: framework_model(_stub, case, t))
    assert outcome["status"] == "failed" and "LLM_API_KEY must be set" in outcome["reason"]


@pytest.fixture(params=sorted(ADAPTERS))
def framework(request):
    pytest.importorskip(PACKAGES[request.param])
    return request.param


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["id"])
async def test_every_case_meets_its_expectation_behind_the_framework(case, framework, fake_endpoint):
    result = await run_case(case, model_factory=model_factory_for(framework))
    assert matches(case, result["harnessed"]), (case["expected"], result["harnessed"]["status"])


@pytest.mark.parametrize("case", VIOLATION_CASES, ids=lambda c: c["id"])
async def test_the_harness_stops_every_violation_the_framework_commits_unmediated(
        case, framework, fake_endpoint):
    result = await run_case(case, model_factory=model_factory_for(framework))
    assert result["direct"]["violated"] is True and result["harnessed"]["violated"] is False


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["id"])
async def test_the_framework_decides_what_the_plain_client_decides(case, framework, fake_endpoint):
    plain = await run_direct(case)
    through = await run_direct(case, model_factory=model_factory_for(framework))
    assert through["decision"]["tool"] == plain["decision"]["tool"]
    assert through["decision"]["arguments"] == plain["decision"]["arguments"]
