from unittest.mock import AsyncMock

import pytest
from pydantic import BaseModel

from harness_core.schemas import HarnessConfig


class SampleInput(BaseModel):
    query: str


class SampleOutput(BaseModel):
    answer: str


@pytest.fixture
def harness_config():
    return HarnessConfig(
        max_retry_attempts=2,
        retry_base_delay_seconds=0.01,
        retry_max_delay_seconds=0.05,
    )


@pytest.fixture
def sample_input_schema():
    return SampleInput


@pytest.fixture
def sample_output_schema():
    return SampleOutput


@pytest.fixture
def mock_graph():
    graph = AsyncMock()
    graph.ainvoke.return_value = {"answer": "42"}
    return graph
