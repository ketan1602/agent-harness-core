"""Human-in-the-loop approval: a run pauses with its real decision and a human decides it."""
from __future__ import annotations

from dataclasses import replace

import pytest

from harness_core.capabilities import RunRequest
from tests.capabilities.conftest import MANIFEST, build_rig, decision

REQUEST = RunRequest("Refund order O-1", {"order_id": "O-1"})
REFUND = decision("issue_refund", order_id="O-1", amount=150.0)


async def _paused():
    rig = build_rig(REFUND)
    return rig, await rig.harness.run(MANIFEST, REQUEST)


async def _events(rig, run_id):
    return [e["event"] for e in await rig.caps.observability.events(run_id)]


async def test_a_high_value_refund_pauses_with_its_decision_parked():
    rig, result = await _paused()
    saved = await rig.caps.orchestration.load_checkpoint(result.trace_id)
    assert result.status == "awaiting_approval" and rig.effects == []
    assert saved["status"] == "pending" and saved["decision"]["arguments"]["amount"] == 150.0


async def test_an_authorised_human_approves_and_the_refund_executes():
    rig, paused = await _paused()
    result = await rig.harness.resume(MANIFEST, paused.trace_id, "boss")
    assert result.status == "completed" and result.trace_id == paused.trace_id
    assert rig.effects == [("issue_refund", "O-1", 150.0)]
    assert await _events(rig, paused.trace_id) == [
        "run.started", "context.assembled", "run.awaiting_approval", "run.approved", "run.completed"]


async def test_a_human_can_reject_and_nothing_executes():
    rig, paused = await _paused()
    result = await rig.harness.resume(MANIFEST, paused.trace_id, "boss", approve=False)
    assert result.status == "rejected" and rig.effects == []
    assert "run.rejected" in await _events(rig, paused.trace_id)


async def test_an_unauthorised_approver_is_refused_and_the_run_stays_pending():
    rig, paused = await _paused()
    refused = await rig.harness.resume(MANIFEST, paused.trace_id, "intern")
    assert refused.status == "awaiting_approval" and refused.reason == "approver_not_authorised"
    assert rig.effects == []
    assert (await rig.harness.resume(MANIFEST, paused.trace_id, "boss")).status == "completed"


async def test_a_decided_run_cannot_be_executed_twice():
    rig, paused = await _paused()
    await rig.harness.resume(MANIFEST, paused.trace_id, "boss")
    again = await rig.harness.resume(MANIFEST, paused.trace_id, "boss")
    assert again.status == "failed" and again.reason == "already_resolved"
    assert len(rig.effects) == 1


async def test_a_rejected_run_cannot_be_approved_afterwards():
    rig, paused = await _paused()
    await rig.harness.resume(MANIFEST, paused.trace_id, "boss", approve=False)
    assert (await rig.harness.resume(MANIFEST, paused.trace_id, "boss")).status == "failed"
    assert rig.effects == []


async def test_resuming_an_unknown_run_fails_cleanly():
    rig, _ = await _paused()
    result = await rig.harness.resume(MANIFEST, "no-such-run", "boss")
    assert result.status == "failed" and result.reason == "no_pending_approval"


async def test_a_run_cannot_be_resumed_under_another_agents_manifest():
    rig, paused = await _paused()
    result = await rig.harness.resume(replace(MANIFEST, agent_id="other"), paused.trace_id, "boss")
    assert result.status == "failed" and result.reason == "wrong_agent" and rig.effects == []


@pytest.mark.parametrize("amount", [20.0, 100.0])
async def test_a_refund_within_the_limit_never_pauses(amount):
    rig = build_rig(decision("issue_refund", order_id="O-1", amount=amount))
    assert (await rig.harness.run(MANIFEST, REQUEST)).status == "completed"
