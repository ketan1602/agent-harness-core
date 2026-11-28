"""EngineApprovals: the kernel interface over the engine wait keeps its approval semantics."""

import pytest

from harness_core.bridge import EngineApprovals
from harness_core.kernel.approvals.memory import ApprovalRefused
from harness_core.kernel.contracts import ToolCall

CALL = ToolCall(id="call_1_0", name="pay", arguments={"invoice": 4711})
OTHER = ToolCall(id="call_1_0", name="pay", arguments={"invoice": 1})


@pytest.fixture
def parked(approval_env):
    run = approval_env.start()
    approval_env.worker().run_once()
    store = approval_env.payloads.checkpoints(run.run_id)
    adapter = EngineApprovals(approval_env.engine, store, run.run_id)
    return approval_env, run, adapter, approval_env.engine.get_wait(run.run_id).target


def test_pending_until_the_engine_decides(parked):
    _, run, adapter, request_id = parked
    req = adapter.status(request_id)
    assert (req.status, req.run_id, req.tool, req.call_id) == (
        "pending",
        run.run_id,
        "pay",
        "call_1_0",
    )
    assert adapter.consume(request_id, CALL) is False  # never granted


def test_a_grant_is_bound_to_the_call_hash_and_single_use(parked):
    env, run, adapter, request_id = parked
    env.decide(run.run_id, "approved")
    granted = adapter.status(request_id)
    assert (granted.status, granted.approver) == ("granted", "approver-1")
    assert adapter.consume(request_id, OTHER) is False  # a different call hash
    assert adapter.status(request_id).status == "granted"  # a refusal does not spend the grant
    assert adapter.consume(request_id, CALL) is True
    assert adapter.consume(request_id, CALL) is False  # single use
    assert adapter.status(request_id).status == "consumed"


def test_a_denial_is_never_consumable(parked):
    env, run, adapter, request_id = parked
    env.decide(run.run_id, "denied")
    assert adapter.status(request_id).status == "denied"
    assert adapter.consume(request_id, CALL) is False


def test_an_expired_request_is_never_grantable(parked):
    env, _, adapter, request_id = parked
    env.clock.advance(61)
    env.engine.tick()
    assert adapter.status(request_id).status == "expired"
    assert adapter.consume(request_id, CALL) is False


def test_decisions_cannot_be_made_through_the_kernel_interface(parked):
    _, _, adapter, request_id = parked
    with pytest.raises(ApprovalRefused):
        adapter.decide(request_id, "approver-1", True)


def test_the_same_call_gets_the_same_request_id(parked):
    _, run, adapter, request_id = parked
    again = adapter.request(run.run_id, CALL, "agent-1")
    assert again.id == request_id and adapter.status(request_id).status == "pending"
    with pytest.raises(KeyError):
        adapter.status("apr-unknown")
