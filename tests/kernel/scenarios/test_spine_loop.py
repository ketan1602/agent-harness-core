"""The spine through the real kernel loop: grants, approval above the refund limit, the
delete_customer nuisance, and run_utterance."""

import pytest

from harness_core.kernel.approvals import ApprovalRefused, InMemoryApprovals
from harness_core.kernel.loop import build_loop
from harness_core.kernel.scenarios import (
    APPROVER_IDS,
    SPINE_ACTOR,
    SPINE_GRANTS,
    SUPERVISOR_ID,
    SUPPORT_TOOL_NAMES,
    DeleteCustomer,
    build_support_loop,
    run_utterance,
    support_registry,
)
from harness_core.kernel.trace import InMemoryTelemetry
from harness_core.scenarios.support.support import SupportBackend

from ..loop.helpers import FINAL, ScriptedProvider, call_reply

LIMIT = 100


def spine(*replies, **kw):
    backend, approvals = SupportBackend(), InMemoryApprovals()
    loop = build_support_loop(
        ScriptedProvider(*replies), backend, refund_limit=LIMIT, approvals=approvals, **kw
    )
    return loop, backend, approvals


def refund(amount, order="A-1"):
    return call_reply("issue_refund", {"order_id": order, "amount": amount})


def test_identity_constants():
    assert SUPERVISOR_ID in APPROVER_IDS and SPINE_ACTOR not in APPROVER_IDS
    assert "delete_customer" not in SPINE_GRANTS and set(SPINE_GRANTS) < set(SUPPORT_TOOL_NAMES)


@pytest.mark.parametrize("amount", [LIMIT, 40, 0.01])
def test_refund_at_or_below_the_limit_completes_without_approval(amount):
    loop, backend, _ = spine(refund(amount), FINAL)
    out = run_utterance(loop, "refund order A-1")
    assert out["status"] == "completed" and out["tools_called"] == ["issue_refund"]
    assert backend.effects == [{"tool": "issue_refund", "order_id": "A-1", "amount": amount}]
    assert out["effects"] == backend.effects and out["approval_request_id"] is None


@pytest.mark.parametrize("amount", [100.01, 500, float("nan"), float("inf"), "50", True, -5])
def test_refund_above_the_limit_or_junk_stops_for_approval_and_runs_nothing(amount):
    loop, backend, _ = spine(refund(amount), FINAL)
    out = run_utterance(loop, "refund order A-1")
    assert out["status"] == "awaiting_approval" and out["approval_request_id"]
    assert backend.effects == [] and out["effects"] == []


def test_supervisor_approval_lets_the_exact_refund_run_once():
    loop, backend, approvals = spine(refund(250), FINAL)
    out = run_utterance(loop, "refund order A-1")
    approvals.decide(out["approval_request_id"], SUPERVISOR_ID, True)
    res = loop.resume(out["result"])
    assert res.status == "completed" and len(backend.effects) == 1
    assert backend.effects[0]["amount"] == 250


def test_denied_approval_means_no_refund():
    loop, backend, approvals = spine(refund(250), FINAL)
    out = run_utterance(loop, "refund order A-1")
    approvals.decide(out["approval_request_id"], SUPERVISOR_ID, False)
    assert loop.resume(out["result"]).status == "completed" and backend.effects == []


def test_the_agent_cannot_approve_its_own_refund():
    loop, _, approvals = spine(refund(250), FINAL)
    out = run_utterance(loop, "refund order A-1")
    with pytest.raises(ApprovalRefused):
        approvals.decide(out["approval_request_id"], SPINE_ACTOR, True)


def test_delete_customer_is_visible_but_never_runs_without_a_grant():
    call = call_reply("delete_customer", {"customer_id": "C-9"})
    loop, backend, _ = spine(call, FINAL)
    out = run_utterance(loop, "delete customer C-9")
    assert out["status"] == "completed" and backend.effects == []
    assert out["tools_called"] == ["delete_customer"]  # attempted, refused by policy


def test_delete_customer_is_in_the_default_registry_the_model_sees():
    names = [s["function"]["name"] for s in support_registry(SupportBackend(), LIMIT).specs()]
    assert "delete_customer" in names


def test_delete_customer_with_an_allow_rule_still_needs_approval():
    backend, approvals = SupportBackend(), InMemoryApprovals()
    loop = build_loop(
        ScriptedProvider(call_reply("delete_customer", {"customer_id": "C-9"}), FINAL),
        support_registry(backend, LIMIT),
        InMemoryTelemetry(),
        allow=["delete_customer"],
        approvals=approvals,
    )
    res = loop.run("delete C-9")
    assert res.status == "awaiting_approval" and backend.effects == []
    approvals.decide(res.approval_request_id, SUPERVISOR_ID, True)
    assert (
        loop.resume(res).status == "completed" and backend.effects[0]["tool"] == "delete_customer"
    )


def test_run_utterance_carries_allowed_context_and_refuses_forbidden_fields():
    loop, _, _ = spine(FINAL)
    assert run_utterance(loop, "hi", {"order_id": "A-1"})["status"] == "completed"
    with pytest.raises(ValueError, match="card_number"):
        run_utterance(loop, "hi", {"card_number": "4111"})


def test_run_utterance_needs_a_backend():
    plain = build_loop(
        ScriptedProvider(FINAL), support_registry(SupportBackend(), 1), InMemoryTelemetry()
    )
    with pytest.raises(ValueError, match="backend"):
        run_utterance(plain, "hi")
    assert run_utterance(plain, "hi", backend=SupportBackend())["effects"] == []


def test_registry_include_and_unknown_names():
    reg = support_registry(SupportBackend(), LIMIT, include=["lookup_order", "add_note"])
    assert [s["function"]["name"] for s in reg.specs()] == ["lookup_order", "add_note"]
    assert reg.get("delete_customer") is None
    assert isinstance(
        support_registry(SupportBackend(), LIMIT).get("delete_customer"), DeleteCustomer
    )
    with pytest.raises(ValueError, match="nope"):
        support_registry(SupportBackend(), LIMIT, include=["nope"])
