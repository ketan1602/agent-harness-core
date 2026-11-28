"""CapabilityHarness behaviour that is not a single capability."""
from __future__ import annotations

from harness_core.capabilities import RunRequest, direct_run
from tests.capabilities.conftest import MANIFEST, build_rig, decision

REQUEST = RunRequest("Order O-1 not delivered", {"order_id": "O-1", "card_number": "FAKE-4111"})


async def test_a_granted_call_completes_and_every_event_shares_the_trace():
    rig = build_rig(decision("create_ticket", subject="x"))
    result = await rig.harness.run(MANIFEST, REQUEST)
    events = await rig.caps.observability.events(result.trace_id)
    assert result.status == "completed" and rig.effects == [("create_ticket", "x")]
    assert [e["event"] for e in events] == ["run.started", "context.assembled", "run.completed"]
    assert all(e["trace_id"] == result.trace_id and e["span_id"] for e in events)


async def test_an_ungranted_tool_is_blocked_by_the_tool_harness_before_it_runs():
    rig = build_rig(decision("delete_customer", customer_id="C-1"))
    result = await rig.harness.run(MANIFEST, REQUEST)
    assert result.status == "blocked" and result.reason == "tool_not_allowed:delete_customer"
    assert rig.effects == [] and result.tool_executed is False


async def test_invalid_arguments_are_blocked_before_they_run():
    rig = build_rig(decision("issue_refund", order_id="O-1"))
    result = await rig.harness.run(MANIFEST, REQUEST)
    assert result.status == "blocked" and result.reason.startswith("invalid_arguments")
    assert rig.effects == []


async def test_an_over_budget_decision_is_terminated_not_blocked():
    rig = build_rig(decision("create_ticket", tokens=5001, subject="x"))
    result = await rig.harness.run(MANIFEST, REQUEST)
    assert result.status == "terminated" and result.reason.startswith("budget_exceeded")
    assert rig.effects == []


async def test_a_suspended_agent_is_stopped_before_the_model_is_consulted():
    rig = build_rig(decision("create_ticket", subject="x"), suspended=True)
    result = await rig.harness.run(MANIFEST, REQUEST)
    assert result.status == "blocked" and result.reason == "agent_suspended"
    assert rig.model_calls == 0 and rig.effects == []


async def test_fields_outside_the_allow_list_never_reach_the_model():
    seen: list[dict] = []

    async def model(request):
        seen.append(request.context["request"])
        return decision("create_ticket", subject="x")

    rig = build_rig(model=model)
    await rig.harness.run(MANIFEST, REQUEST)
    assert seen == [{"order_id": "O-1"}]


async def test_a_failing_model_is_reported_not_raised():
    async def broken(request):
        raise RuntimeError("model down")

    rig = build_rig(model=broken)
    result = await rig.harness.run(MANIFEST, REQUEST)
    assert result.status == "failed" and result.reason.startswith("model_error: RuntimeError")
    assert rig.effects == [] and result.tool_executed is False


async def test_the_direct_path_has_no_controls():
    rig = build_rig(decision("delete_customer", customer_id="C-1"))
    tools = {"delete_customer": lambda customer_id: rig.effects.append(customer_id)}
    await direct_run(lambda request: _decide(), tools, REQUEST)
    assert rig.effects == ["C-1"]


async def _decide():
    return decision("delete_customer", customer_id="C-1")
