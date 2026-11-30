"""Human gate flow — ApprovalRequiredSignal, pause, and resume."""
from unittest.mock import AsyncMock

from harness_core.harness import AgentHarness
from harness_core.signals import ApprovalRequiredSignal
from harness_core.stores.base import ApprovalRecord


def _make_harness(graph, harness_config, sample_input_schema, sample_output_schema,
                  null_stores):
    return AgentHarness(
        graph=graph,
        agent_name="test-agent",
        agent_version="1.0.0",
        input_schema=sample_input_schema,
        output_schema=sample_output_schema,
        config=harness_config,
        stores=null_stores,
    )


async def test_approval_signal_returns_awaiting_approval(
    harness_config, sample_input_schema, sample_output_schema, null_stores
):
    graph = AsyncMock()
    graph.ainvoke.side_effect = ApprovalRequiredSignal("gate-1", "approve delete?")
    harness = _make_harness(graph, harness_config, sample_input_schema,
                            sample_output_schema, null_stores)
    result = await harness.run({"query": "hello"})

    assert result.awaiting_approval is True
    assert result.gate_id == "gate-1"
    assert result.success is False


async def test_resume_with_pending_gate_returns_pending_error(
    harness_config, sample_input_schema, sample_output_schema, null_stores
):
    record = ApprovalRecord(gate_id="gate-1", run_id="run-1", prompt="approve?",
                            status="pending", created_at="2026-01-01T00:00:00")
    null_stores.approval.get = AsyncMock(return_value=record)
    harness = _make_harness(AsyncMock(), harness_config, sample_input_schema,
                            sample_output_schema, null_stores)

    result = await harness.resume("run-1", "gate-1")

    assert result.awaiting_approval is True
    assert result.error_type == "PendingApproval"


async def test_resume_with_rejected_gate_returns_failed(
    harness_config, sample_input_schema, sample_output_schema, null_stores
):
    record = ApprovalRecord(gate_id="gate-1", run_id="run-1", prompt="approve?",
                            status="rejected", created_at="2026-01-01T00:00:00")
    null_stores.approval.get = AsyncMock(return_value=record)
    harness = _make_harness(AsyncMock(), harness_config, sample_input_schema,
                            sample_output_schema, null_stores)

    result = await harness.resume("run-1", "gate-1")

    assert result.success is False
    assert result.error_type == "ApprovalRejected"


async def test_resume_with_approved_gate_reruns(
    harness_config, sample_input_schema, sample_output_schema, null_stores
):
    from harness_core.stores.base import CheckpointRecord
    record = ApprovalRecord(gate_id="gate-1", run_id="run-1", prompt="approve?",
                            status="approved", created_at="2026-01-01T00:00:00")
    checkpoint = CheckpointRecord(run_id="run-1", agent_name="test-agent",
                                  state={"query": "hello"}, created_at="2026-01-01T00:00:00")
    null_stores.approval.get = AsyncMock(return_value=record)
    null_stores.checkpoint.load = AsyncMock(return_value=checkpoint)
    graph = AsyncMock()
    graph.ainvoke.return_value = {"answer": "42"}
    harness = _make_harness(graph, harness_config, sample_input_schema,
                            sample_output_schema, null_stores)

    result = await harness.resume("run-1", "gate-1")

    assert result.success is True


async def test_resume_with_missing_gate_returns_not_found(
    harness_config, sample_input_schema, sample_output_schema, null_stores
):
    null_stores.approval.get = AsyncMock(return_value=None)
    harness = _make_harness(AsyncMock(), harness_config, sample_input_schema,
                            sample_output_schema, null_stores)

    result = await harness.resume("run-1", "gate-999")

    assert result.error_type == "GateNotFound"
