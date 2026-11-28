"""Approval expiry: pending past the ttl is expired and fails closed; decided requests are untouched."""

import pytest

from harness_core.kernel.approvals import (
    DEFAULT_TTL_S,
    ApprovalRefused,
    ExpiringApprovals,
    FileApprovals,
    InMemoryApprovals,
    ttl_from_env,
)
from harness_core.kernel.contracts import ToolCall

CALL = ToolCall(id="c1", name="drop", arguments={"t": "a"})
OTHER = ToolCall(id="c1", name="drop", arguments={"t": "b"})


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


@pytest.fixture
def rig():
    clock = Clock()
    return ExpiringApprovals(InMemoryApprovals(), 300, clock), clock


def test_default_ttl_is_300_seconds():
    assert DEFAULT_TTL_S == 300.0 and ttl_from_env({}) == 300.0


def test_299_seconds_is_still_pending_and_decidable(rig):
    ap, clock = rig
    req = ap.request("run1", CALL, "agent")
    clock.t += 299
    assert ap.status(req.id).status == "pending"
    assert ap.decide(req.id, "alice", True).status == "granted"


def test_301_seconds_is_expired(rig):
    ap, clock = rig
    req = ap.request("run1", CALL, "agent")
    clock.t += 301
    assert ap.status(req.id).status == "expired"


def test_exactly_ttl_is_expired_the_documented_boundary(rig):
    ap, clock = rig
    req = ap.request("run1", CALL, "agent")
    clock.t += 300
    assert ap.status(req.id).status == "expired"


def test_expired_cannot_be_decided_or_consumed(rig):
    ap, clock = rig
    req = ap.request("run1", CALL, "agent")
    clock.t += 301
    for granted in (True, False):
        with pytest.raises(ApprovalRefused, match="expired"):
            ap.decide(req.id, "alice", granted)
    assert ap.consume(req.id, CALL) is False


def test_expired_stays_expired_if_the_clock_moves_back(rig):
    ap, clock = rig
    req = ap.request("run1", CALL, "agent")
    clock.t += 301
    assert ap.status(req.id).status == "expired"
    clock.t -= 1000
    assert ap.status(req.id).status == "expired"
    with pytest.raises(ApprovalRefused):
        ap.decide(req.id, "alice", True)


def test_granted_before_expiry_is_consumable_once_after_the_deadline(rig):
    ap, clock = rig
    req = ap.request("run1", CALL, "agent")
    clock.t += 299
    ap.decide(req.id, "alice", True)
    clock.t += 5000
    assert ap.status(req.id).status == "granted"
    assert ap.consume(req.id, CALL) is True
    assert ap.consume(req.id, CALL) is False
    assert ap.status(req.id).status == "consumed"


def test_denied_request_never_turns_expired(rig):
    ap, clock = rig
    req = ap.request("run1", CALL, "agent")
    ap.decide(req.id, "alice", False)
    clock.t += 10_000
    assert ap.status(req.id).status == "denied"


def test_self_approval_floor_and_call_binding_are_the_inners(rig):
    ap, _ = rig
    req = ap.request("run1", CALL, "agent")
    with pytest.raises(ApprovalRefused):
        ap.decide(req.id, "agent", True)
    ap.decide(req.id, "alice", True)
    assert ap.consume(req.id, OTHER) is False
    assert ap.consume(req.id, CALL) is True


def test_pending_request_unknown_to_the_wrapper_is_expired_fail_closed(tmp_path):
    inner = FileApprovals(tmp_path / "ap")
    req = inner.request("run1", CALL, "agent")  # created by another process
    ap = ExpiringApprovals(inner, 300, Clock())
    assert ap.status(req.id).status == "expired"
    inner.decide(req.id, "alice", True)
    assert ap.status(req.id).status == "granted"


@pytest.mark.parametrize("bad", ["abc", "", "0", "-5", "nan", "inf"])
def test_env_value_errors_name_the_variable_only(bad):
    with pytest.raises(ValueError, match="HARNESS_APPROVAL_TIMEOUT_S") as err:
        ttl_from_env({"HARNESS_APPROVAL_TIMEOUT_S": bad})
    assert bad not in str(err.value) or bad == ""


def test_env_value_is_used(monkeypatch):
    assert ttl_from_env({"HARNESS_APPROVAL_TIMEOUT_S": "42.5"}) == 42.5
    monkeypatch.setenv("HARNESS_APPROVAL_TIMEOUT_S", "60")
    assert ttl_from_env() == 60.0


@pytest.mark.parametrize("bad", [0, -1, float("nan"), float("inf")])
def test_constructor_rejects_a_bad_ttl(bad):
    with pytest.raises(ValueError, match="ttl_s"):
        ExpiringApprovals(InMemoryApprovals(), bad)
