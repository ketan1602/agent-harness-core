import pytest

from harness_core.harness import AgentHarness


@pytest.fixture
def harness(harness_config, mock_graph, sample_input_schema, sample_output_schema, null_stores):
    return AgentHarness(
        graph=mock_graph,
        agent_name="test-agent",
        agent_version="1.0.0",
        input_schema=sample_input_schema,
        output_schema=sample_output_schema,
        config=harness_config,
        stores=null_stores,
    )


async def test_successful_run_returns_success_true(harness):
    result = await harness.run({"query": "hello"})
    assert result.success is True


async def test_run_id_is_unique(harness):
    results = [await harness.run({"query": "hello"}) for _ in range(10)]
    ids = [r.run_id for r in results]
    assert len(set(ids)) == 10


async def test_cost_recorded_after_run(harness):
    result = await harness.run({"query": "hello"})
    assert result.cost_usd >= 0


async def test_lifecycle_states_recorded(harness):
    result = await harness.run({"query": "hello"})
    states = [s["state"] for s in result.lifecycle_states]
    assert "INITIALISING" in states
    assert "READY" in states
    assert "RUNNING" in states
    assert "COMPLETED" in states


async def test_audit_events_present(harness):
    result = await harness.run({"query": "hello"})
    event_types = [e["event_type"] for e in result.audit_events]
    assert "run_start" in event_types
    assert "run_complete" in event_types
