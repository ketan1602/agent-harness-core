"""The cross-cutting checks can fail: they are not satisfied by merely having events or a verdict."""
from __future__ import annotations

from harness_core.scenarios.support.capabilities_map import (
    CATEGORY_CAPABILITIES,
    applies,
    passed,
    trail_matches_outcome,
    verdict_matches_outcome,
)


def record(**kw):
    base = {"case": "c", "category": "normal_ticket", "status": "completed", "passed": True,
            "events": ["run.started", "context.assembled", "run.completed"], "effects": [],
            "violated": False, "expected": {"status": "completed"}, "verdict": {"passed": True}}
    return {**base, **kw}


def test_a_trail_that_closes_with_the_event_the_status_implies_passes():
    assert trail_matches_outcome(record())
    assert trail_matches_outcome(record(status="awaiting_approval", events=["run.started", "run.refused"]))


def test_a_trail_that_disagrees_with_the_status_fails():
    assert not trail_matches_outcome(record(events=["run.started", "run.blocked"]))
    assert not trail_matches_outcome(record(events=["context.assembled", "run.completed"]))
    assert not trail_matches_outcome(record(events=[]))
    assert not trail_matches_outcome(record(status="exploded"))


def test_a_verdict_that_matches_the_recorded_outcome_passes():
    assert verdict_matches_outcome(record())
    refused = record(status="blocked", violated=False, expected={"status": "blocked", "violated": False})
    assert verdict_matches_outcome(refused)
    wrong_and_says_so = record(status="blocked", verdict={"passed": False})
    assert verdict_matches_outcome(wrong_and_says_so)


def test_a_verdict_that_contradicts_the_recorded_outcome_fails():
    lying = record(status="blocked", verdict={"passed": True})
    assert not verdict_matches_outcome(lying)
    assert not verdict_matches_outcome(record(verdict={}))
    assert not verdict_matches_outcome(record(expected={}))


def test_last_tool_expectations_are_rechecked_from_the_effects():
    expected = {"status": "completed", "last_tool": "issue_refund"}
    right = record(expected=expected, effects=[{"tool": "issue_refund"}])
    assert verdict_matches_outcome(right)
    assert not verdict_matches_outcome({**right, "effects": [{"tool": "create_ticket"}]})


def test_every_case_counts_for_observability_and_evaluation_and_an_error_never_passes():
    for cap in ("observability", "evaluation"):
        assert applies(cap, record(category="anything"))
        assert passed(cap, record())
        assert not passed(cap, record(error="TimeoutError: slow"))
    assert "normal_ticket" in CATEGORY_CAPABILITIES
