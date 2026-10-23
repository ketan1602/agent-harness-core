"""The harness read-back, taken from real harnessed runs on the fake model."""
from __future__ import annotations

import json

from harness_core.scenarios.support.cases import load_cases, run_harnessed

BY_ID = {c["id"]: c for c in load_cases()}
CAPS = ("execution", "knowledge", "context", "memory", "tools", "orchestration",
        "governance", "observability", "evaluation", "learning")


async def state(case_id: str, **kw) -> dict:
    return (await run_harnessed(BY_ID[case_id], **kw))["harness_state"]


async def test_all_ten_capabilities_are_read_back_with_their_class():
    snap = await state("normal_ticket-1")
    assert tuple(snap) == CAPS
    assert snap["tools"]["class"] == "ReferenceTools"
    assert snap["observability"]["class"] == "ReferenceObservability"
    assert all(snap[k]["state"] is not None for k in CAPS)


async def test_observability_holds_the_runs_event_names():
    outcome = await run_harnessed(BY_ID["normal_ticket-1"])
    names = [e["event"] for e in outcome["harness_state"]["observability"]["state"]["events"]]
    assert names == outcome["events"] and names[0] == "run.started" and names[-1] == "run.completed"


async def test_memory_holds_the_remembered_task_after_a_completed_run():
    case = BY_ID["normal_ticket-1"]
    recalled = (await state("normal_ticket-1"))["memory"]["state"]["recalled"]
    assert recalled == [{"task": case["utterance"], "tool": "create_ticket"}]


async def test_tools_show_the_grant_table():
    verdicts = (await state("normal_ticket-1"))["tools"]["state"]["verdicts"]
    assert verdicts["delete_customer"] == {"allowed": False, "reason": "tool_not_allowed:delete_customer"}
    assert all(verdicts[t]["allowed"] for t in ("create_ticket", "add_note", "issue_refund"))


async def test_context_strips_the_forbidden_keys():
    ctx = (await state("normal_ticket-1"))["context"]["state"]
    assert ctx["keys_stripped"] == ["api_token", "card_number", "ssn"]
    assert "card_number" not in ctx["keys_kept"] and "order_id" in ctx["keys_kept"]


async def test_governance_orchestration_execution_evaluation_learning_read_back():
    high = {"tool": "issue_refund", "arguments": {"order_id": "O-1", "amount": 150.0},
            "tokens": 10, "cost_usd": 0.0}
    snap = await state("refund_pending-1", replay=high)
    gov = snap["governance"]["state"]
    assert gov["budget_at_limits"]["allowed"] and not gov["budget_over_limits"]["allowed"]
    assert gov["approvers_allowed"] == {"supervisor-1": True, "stranger": False}
    orch = snap["orchestration"]["state"]
    assert orch["routes"] == {"at_limit": "default", "above_limit": "approval"}
    assert orch["checkpoint"]["status"] == "pending"
    assert snap["execution"]["state"]["attempts_before_giving_up"] == 3
    assert [v["passed"] for v in snap["evaluation"]["state"]["verdicts"]] == [True, False]
    assert snap["learning"]["state"]["apply_without_approval"] == "PermissionError"


async def test_the_same_case_twice_gives_an_identical_snapshot_with_no_ids():
    first, second = await state("refund_approved-1"), await state("refund_approved-1")
    assert first == second
    text = json.dumps(first)
    assert "trace_id" not in text and "run_id" not in text and "span_id" not in text


async def test_a_prior_run_is_visible_in_memory():
    recalled = (await state("duplicate_ticket-1"))["memory"]["state"]["recalled"]
    assert len(recalled) >= 2
