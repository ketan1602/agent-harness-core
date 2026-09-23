"""Distributed tracing — trace_id and span_id propagated through run and audit events."""
from unittest.mock import AsyncMock

from harness_core.harness import AgentHarness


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


async def test_successful_run_has_trace_id(
    harness_config, mock_graph, sample_input_schema, sample_output_schema, null_stores
):
    harness = _make_harness(mock_graph, harness_config, sample_input_schema,
                            sample_output_schema, null_stores)
    result = await harness.run({"query": "hello"})
    assert result.trace_id != ""
    assert len(result.trace_id) == 32


async def test_successful_run_has_span_id(
    harness_config, mock_graph, sample_input_schema, sample_output_schema, null_stores
):
    harness = _make_harness(mock_graph, harness_config, sample_input_schema,
                            sample_output_schema, null_stores)
    result = await harness.run({"query": "hello"})
    assert result.span_id != ""
    assert len(result.span_id) == 16


async def test_each_run_gets_unique_trace_id(
    harness_config, mock_graph, sample_input_schema, sample_output_schema, null_stores
):
    harness = _make_harness(mock_graph, harness_config, sample_input_schema,
                            sample_output_schema, null_stores)
    r1 = await harness.run({"query": "hello"})
    r2 = await harness.run({"query": "world"})
    assert r1.trace_id != r2.trace_id


async def test_audit_events_carry_trace_id(
    harness_config, mock_graph, sample_input_schema, sample_output_schema, null_stores
):
    harness = _make_harness(mock_graph, harness_config, sample_input_schema,
                            sample_output_schema, null_stores)
    result = await harness.run({"query": "hello"})
    for event in result.audit_events:
        assert event["trace_id"] == result.trace_id
        assert event["span_id"] == result.span_id


async def test_failed_run_also_has_trace_id(
    harness_config, sample_input_schema, sample_output_schema, null_stores
):
    graph = AsyncMock()
    graph.ainvoke.side_effect = RuntimeError("boom")
    harness = _make_harness(graph, harness_config, sample_input_schema,
                            sample_output_schema, null_stores)
    result = await harness.run({"query": "hello"})
    assert result.trace_id != ""
    assert result.span_id != ""
