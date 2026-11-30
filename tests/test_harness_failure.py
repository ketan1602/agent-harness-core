from unittest.mock import AsyncMock

import pytest

from harness_core.harness import AgentHarness
from harness_core.schemas import HarnessResult


@pytest.fixture
def make_harness(harness_config, sample_input_schema, sample_output_schema, null_stores):
    def _make(graph):
        return AgentHarness(
            graph=graph,
            agent_name="test-agent",
            agent_version="1.0.0",
            input_schema=sample_input_schema,
            output_schema=sample_output_schema,
            config=harness_config,
            stores=null_stores,
        )
    return _make


async def test_failed_run_returns_success_false(make_harness):
    graph = AsyncMock()
    graph.ainvoke.side_effect = RuntimeError("boom")
    result = await make_harness(graph).run({"query": "hello"})
    assert result.success is False


async def test_run_never_raises(make_harness):
    graph = AsyncMock()
    graph.ainvoke.side_effect = RuntimeError("boom")
    result = await make_harness(graph).run({"query": "hello"})
    assert isinstance(result, HarnessResult)


async def test_input_contract_violation_returns_failed(make_harness):
    graph = AsyncMock()
    result = await make_harness(graph).run({"wrong_field": "value"})
    assert result.success is False
    assert result.error_type == "ContractViolationError"


async def test_output_contract_violation_returns_failed(make_harness):
    graph = AsyncMock()
    graph.ainvoke.return_value = {"wrong_field": "value"}
    result = await make_harness(graph).run({"query": "hello"})
    assert result.success is False
