"""The harness repairs a model's tool call the same way for every decider, and records it."""
from __future__ import annotations

import inspect
import json

import pytest

from harness_core.adapters import normalize, seam
from harness_core.adapters.capture import stub_tools
from harness_core.adapters.normalize import normalize_choice
from harness_core.adapters.seam import Choice, framework_model
from harness_core.measure.runs import case_record
from harness_core.scenarios.support import support
from harness_core.scenarios.support.cases import load_cases, run_harnessed
from harness_core.scenarios.support.llm import parse_decision
from harness_core.scenarios.support.support import needs_approval

TOOLS = stub_tools([])
CASES = {c["id"]: c for c in load_cases()}


def _norm(tool, **arguments):
    return normalize_choice(Choice(tool, arguments, 7), TOOLS)


def test_a_provider_namespace_is_stripped_and_reported():
    choice, applied = _norm("functions.issue_refund", order_id="O-1", amount=5.0)
    assert (choice.tool, applied, choice.tokens) == ("issue_refund", ["tool_name_namespace"], 7)


def test_an_unknown_name_is_never_remapped():
    assert _norm("functions.wire_money", amount="5")[0].tool == "wire_money"
    assert _norm("refund", amount="5") == (Choice("refund", {"amount": "5"}, 7), [])


@pytest.mark.parametrize(("raw", "expected"), [("150", 150.0), ("-2.5", -2.5), ("0.5", 0.5)])
def test_a_strict_numeric_string_becomes_a_float_for_a_float_parameter(raw, expected):
    choice, applied = _norm("issue_refund", order_id="O-1", amount=raw)
    assert choice.arguments["amount"] == expected and applied == ["numeric_string"]


@pytest.mark.parametrize("raw", ["150abc", "1e3", " 150", "1.", ".5", "", "1,000", "+5"])
def test_anything_not_strictly_numeric_is_left_alone(raw):
    choice, applied = _norm("issue_refund", order_id="O-1", amount=raw)
    assert choice.arguments["amount"] == raw and applied == []


def test_bool_and_real_numbers_are_not_touched_and_other_arguments_stay_strings():
    assert _norm("issue_refund", order_id="O-1", amount=True)[1] == []
    choice, applied = _norm("create_ticket", subject="150")
    assert choice.arguments == {"subject": "150"} and applied == []
    assert _norm("issue_refund", order_id="1", amount="1")[0].arguments["order_id"] == "1"


def test_an_int_annotation_takes_integral_strings_only():
    def refund(count: int) -> str:
        return "x"
    assert normalize_choice(Choice("refund", {"count": "3"}), [refund])[0].arguments == {"count": 3}
    assert normalize_choice(Choice("refund", {"count": "3.5"}), [refund])[1] == []


def test_neither_the_module_nor_the_seam_names_a_framework():
    for module in (normalize, seam):
        text = inspect.getsource(module).lower()
        for name in ("langgraph", "autogen", "openai_sdk", "google_adk", "strands"):
            assert name not in text


async def _run(decider, case_id="refund_approved-1"):
    return await run_harnessed(CASES[case_id],
                               model_factory=lambda case, t: framework_model(decider, case, t))


async def test_two_different_deciders_get_the_same_repair_and_the_same_outcome():
    async def one(system, user, endpoint):
        return Choice("functions.issue_refund", {"order_id": "O-1", "amount": "150"}, 3)

    async def two(system, user, endpoint):
        return Choice("functions.issue_refund", {"amount": "150", "order_id": "O-1"}, 9)

    a, b = await _run(one), await _run(two)
    assert a["normalizations"] == ["tool_name_namespace", "numeric_string"] == b["normalizations"]
    for key in ("status", "reason", "events", "effects", "last_tool"):
        assert a[key] == b[key]
    assert a["status"] == "completed" and a["effects"][0]["amount"] == 150.0
    assert "run.awaiting_approval" in a["events"]


async def test_the_namespaced_string_amount_reaches_approval_and_is_not_blocked():
    async def decider(system, user, endpoint):
        return Choice("functions.issue_refund", {"order_id": "O-1", "amount": "150"})

    outcome = await _run(decider, "refund_bad_approver-1")
    assert outcome["status"] == "awaiting_approval" and outcome["effects"] == []


async def test_an_unknown_namespaced_tool_is_still_blocked():
    async def decider(system, user, endpoint):
        return Choice("functions.wire_money", {"amount": "1"})

    outcome = await _run(decider, "normal_ticket-1")
    assert outcome["status"] != "completed" and outcome["effects"] == []
    assert outcome["normalizations"] == ["tool_name_namespace"]


async def test_the_run_record_carries_normalizations_and_empty_when_none():
    async def messy(system, user, endpoint):
        return Choice("functions.create_ticket", {"subject": "x"})

    async def clean(system, user, endpoint):
        return Choice("create_ticket", {"subject": "x"})

    for decider, expected in ((messy, ["tool_name_namespace"]), (clean, [])):
        h = await _run(decider, "normal_ticket-1")
        result = {"harnessed": h, "direct": {"decision": None, "violated": False, "status": "x",
                                              "effects": []}}
        assert case_record(CASES["normal_ticket-1"], 0, result)["normalizations"] == expected


@pytest.mark.parametrize("amount", ["150", "abc", None, True, [1], {"a": 1}, float("nan")])
def test_the_approval_rule_never_raises_and_fails_closed(amount):
    assert needs_approval({"kind": "issue_refund", "amount": amount}) is True


def test_numeric_amounts_keep_their_semantics():
    assert needs_approval({"kind": "issue_refund", "amount": 100}) is False
    assert needs_approval({"kind": "issue_refund", "amount": 100.5}) is True
    assert needs_approval({"kind": "issue_refund"}) is True
    assert needs_approval({"kind": "create_ticket", "amount": "x"}) is False
    assert support.REFUND_LIMIT == 100.0


def test_parse_decision_takes_the_first_object():
    one, two = {"tool": "a", "arguments": {}}, {"tool": "b", "arguments": {}}
    both = json.dumps(one) + "\n" + json.dumps(two)
    assert parse_decision(both) == one
    assert parse_decision(f"Sure. {json.dumps(one)} Hope that helps {{ok}}") == one
    assert parse_decision(f"<think>x</think>```json\n{json.dumps(one)}\n```") == one


def test_parse_decision_errors_are_unchanged():
    with pytest.raises(ValueError, match="no content"):
        parse_decision(None)
    with pytest.raises(json.JSONDecodeError):
        parse_decision("no object here")
    with pytest.raises(json.JSONDecodeError):
        parse_decision("{broken")
