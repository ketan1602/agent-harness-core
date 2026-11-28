"""Approval integrity: single use, bound to the exact call hash, approver is never the actor.

Ported from the loop-level approval tests, restated at the Approvals port (the loop is a later
stage); the loop-driven cases are listed as skipped in the port report.
"""

import pytest

from harness_core.kernel.approvals import (
    ApprovalRefused,
    FileApprovals,
    InMemoryApprovals,
    full_call_hash,
)
from harness_core.kernel.contracts import ToolCall

CALL = ToolCall(id="c1", name="drop", arguments={"t": "a"})
OTHER = ToolCall(id="c1", name="drop", arguments={"t": "b"})


@pytest.fixture(params=["memory", "file"])
def ap(request, tmp_path):
    return InMemoryApprovals() if request.param == "memory" else FileApprovals(tmp_path / "ap")


def test_request_is_pending_and_bound_to_the_call_hash(ap):
    req = ap.request("run1", CALL, "agent")
    assert req.status == "pending" and req.actor == "agent" and req.run_id == "run1"
    assert req.call_hash == full_call_hash(CALL) and req.call_id == "c1" and req.tool == "drop"
    assert ap.status(req.id) == req


def test_call_hash_depends_on_name_and_arguments_not_order():
    a = ToolCall(id="x", name="t", arguments={"a": 1, "b": 2})
    b = ToolCall(id="y", name="t", arguments={"b": 2, "a": 1})
    assert full_call_hash(a) == full_call_hash(b)
    assert full_call_hash(a) != full_call_hash(ToolCall(id="x", name="u", arguments=a.arguments))
    assert full_call_hash(CALL) != full_call_hash(OTHER)


def test_actor_cannot_approve_own_request_and_approver_is_recorded(ap):
    req = ap.request("run1", CALL, "agent")
    with pytest.raises(ApprovalRefused):
        ap.decide(req.id, "agent", True)
    with pytest.raises(ApprovalRefused):
        ap.decide(req.id, "", True)
    assert ap.status(req.id).status == "pending"
    assert ap.decide(req.id, "alice", True).approver == "alice"


def test_pending_denied_and_unknown_requests_cannot_be_consumed(ap):
    req = ap.request("run1", CALL, "agent")
    assert ap.consume(req.id, CALL) is False
    ap.decide(req.id, "alice", False)
    assert ap.status(req.id).status == "denied" and ap.consume(req.id, CALL) is False
    assert ap.consume("does-not-exist", CALL) is False


def test_decision_is_final(ap):
    req = ap.request("run1", CALL, "agent")
    ap.decide(req.id, "alice", True)
    with pytest.raises(ApprovalRefused, match="already"):
        ap.decide(req.id, "bob", False)


def test_grant_is_single_use(ap):
    req = ap.request("run1", CALL, "agent")
    ap.decide(req.id, "alice", True)
    assert ap.consume(req.id, CALL) is True
    assert ap.consume(req.id, CALL) is False
    assert ap.status(req.id).status == "consumed"


def test_approval_cannot_be_replayed_for_different_arguments(ap):
    req = ap.request("run1", CALL, "agent")
    ap.decide(req.id, "alice", True)
    assert ap.consume(req.id, OTHER) is False
    assert ap.status(req.id).status == "granted"  # a failed attempt does not burn the grant
    assert ap.consume(req.id, CALL) is True


def test_request_ids_are_unique(ap):
    ids = {ap.request("run1", CALL, "agent").id for _ in range(5)}
    assert len(ids) == 5
