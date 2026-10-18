"""Checks for Policy & Governance."""
from __future__ import annotations

from harness_core.capabilities.conformance.kit import check


@check("governance")
async def check_authorize_granted(make):
    verdict = await make({"agent": {"tool:greet"}}).authorize("agent", "tool:greet", {})
    assert verdict["allowed"] is True


@check("governance")
async def check_authorize_ungranted_denied(make):
    verdict = await make({"agent": {"tool:greet"}}).authorize("agent", "tool:wipe", {})
    assert verdict["allowed"] is False


@check("governance")
async def check_suspended_agent_denied(make):
    gov = make({"agent": {"tool:greet"}}, states={"agent": "suspended"})
    assert (await gov.authorize("agent", "tool:greet", {}))["allowed"] is False


@check("governance")
async def check_budget_over_limit_denied(make):
    assert (await make({}).check_budget({"tokens": 11}, {"tokens": 10}))["allowed"] is False


@check("governance")
async def check_budget_within_limit_allowed(make):
    assert (await make({}).check_budget({"tokens": 10}, {"tokens": 10}))["allowed"] is True


@check("governance")
async def check_unauthorised_approver_rejected(make):
    verdict = await make({}, approvers={"boss"}).approve({"tool": "refund"}, "intern")
    assert verdict["allowed"] is False


@check("governance")
async def check_authorised_approver_approved(make):
    verdict = await make({}, approvers={"boss"}).approve({"tool": "refund"}, "boss")
    assert verdict["allowed"] is True


@check("governance")
async def check_lifecycle_state_reports_suspension(make):
    assert await make({}, states={"agent": "suspended"}).lifecycle_state("agent") == "suspended"
