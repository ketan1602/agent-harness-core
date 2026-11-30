import pytest

from harness_core.cost import CostTracker
from harness_core.schemas import HarnessConfig


@pytest.fixture
def tracker():
    cfg = HarnessConfig(input_price_per_m_tokens=3.0, output_price_per_m_tokens=15.0)
    return CostTracker("run-1", cfg)


def test_record_accumulates_costs(tracker):
    tracker.record("node1", 100, 50)
    tracker.record("node2", 200, 100)
    assert tracker.total_input_tokens() == 300
    assert tracker.total_output_tokens() == 150


def test_total_cost_calculation_is_correct(tracker):
    tracker.record("node1", 1_000_000, 1_000_000)
    expected = 3.0 + 15.0
    assert abs(tracker.total_cost_usd() - expected) < 0.001


def test_breakdown_returns_per_node_data(tracker):
    tracker.record("node1", 100, 50)
    breakdown = tracker.breakdown()
    assert len(breakdown) == 1
    assert breakdown[0]["node"] == "node1"


def test_zero_tokens_produces_zero_cost(tracker):
    tracker.record("node1", 0, 0)
    assert tracker.total_cost_usd() == 0.0
