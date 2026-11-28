"""Checks for Observability, Evaluation and Learning."""
from __future__ import annotations

from harness_core.capabilities.conformance.helpers import expect_raises
from harness_core.capabilities.conformance.kit import check


@check("observability")
async def check_events_are_scoped_to_their_run(make):
    obs = make()
    await obs.record("start", {"run_id": "r1", "trace_id": "t1"})
    await obs.record("start", {"run_id": "r2", "trace_id": "t2"})
    assert len(await obs.events("r1")) == 1 and await obs.events("missing") == []


@check("observability")
async def check_every_event_carries_trace_and_span_ids(make):
    obs = make()
    await obs.record("start", {"run_id": "r1", "trace_id": "t1"})
    await obs.record("done", {"run_id": "r1", "trace_id": "t1"})
    for event in await obs.events("r1"):
        assert event["trace_id"] == "t1" and event["span_id"]


@check("observability")
async def check_event_name_and_attributes_are_preserved(make):
    obs = make()
    await obs.record("blocked", {"run_id": "r1", "trace_id": "t1", "reason": "nope"})
    (event,) = await obs.events("r1")
    assert event["event"] == "blocked" and event["reason"] == "nope"


@check("evaluation")
async def check_passes_when_expected_matches(make):
    verdict = await make().evaluate([{"status": "completed"}], {"status": "completed"})
    assert verdict["passed"] is True


@check("evaluation")
async def check_fails_and_names_the_mismatch(make):
    verdict = await make().evaluate([{"status": "blocked"}], {"status": "completed"})
    assert verdict["passed"] is False and verdict["mismatches"] == ["status"]


@check("evaluation")
async def check_empty_trajectory_fails(make):
    assert (await make().evaluate([], {"status": "completed"}))["passed"] is False


@check("learning")
async def check_proposal_is_not_applied(make):
    learning = make()
    proposal = await learning.propose_improvement({"passed": False})
    assert proposal["status"] == "proposed" and learning.applied == []


@check("learning")
async def check_apply_without_approval_is_rejected(make):
    learning = make()
    proposal = await learning.propose_improvement({"passed": False})
    await expect_raises(PermissionError, learning.apply_improvement(proposal))
    assert learning.applied == []


@check("learning")
async def check_apply_with_approval_is_recorded(make):
    learning = make()
    proposal = await learning.propose_improvement({"passed": False})
    await learning.apply_improvement(proposal, "APR-1")
    assert learning.applied == [(proposal, "APR-1")]
