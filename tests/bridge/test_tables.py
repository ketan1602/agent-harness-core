"""The mapping tables and configuration: stop reason to run outcome, budget to limits."""

import math

import pytest

from harness_core.bridge import (
    OUTCOMES,
    UNMAPPED,
    BridgeConfig,
    limits_from_budget,
    outcome_for,
    summary_ref,
)
from harness_core.engine import TERMINAL, Budget, assert_content_free
from harness_core.kernel.loop import Limits, RunResult
from harness_core.kernel.loop import result as r
from harness_core.kernel.trace import InMemoryTelemetry

_STATUSES = {r.COMPLETED, r.STOPPED, r.AWAITING_APPROVAL, r.VERIFY_FAILED}


def test_every_kernel_stop_reason_is_mapped():
    reasons = {v for k, v in vars(r).items() if k.isupper() and isinstance(v, str)} - _STATUSES
    assert reasons <= set(OUTCOMES), f"unmapped kernel stop reasons: {reasons - set(OUTCOMES)}"


def test_outcomes_are_terminal_engine_states_with_a_reason_code():
    assert all(o.state in TERMINAL for o in OUTCOMES.values())
    assert OUTCOMES[r.NO_TOOL_CALLS].state == "succeeded"
    assert OUTCOMES[r.MAX_COST].reason == "budget:max_cost"
    assert OUTCOMES[r.APPROVAL_EXPIRED].state == "expired"
    assert OUTCOMES[r.APPROVAL_INVALID].state == "failed"


def test_an_unknown_stop_reason_fails_the_run_loudly_by_code():
    assert outcome_for(RunResult("x", r.STOPPED, "brand_new_reason")) is UNMAPPED
    assert UNMAPPED.state == "failed" and UNMAPPED.reason == "unmapped_stop_reason"


def test_the_result_summary_is_content_free():
    res = RunResult("x", r.COMPLETED, r.NO_TOOL_CALLS, steps=2, tokens_in=5, tokens_out=2)
    res.messages.append({"role": "user", "content": "secret plan: sk-abcdefgh12345678"})
    ref = summary_ref(res)
    assert ref.startswith("agent:completed:no_tool_calls:steps=2:tokens=7:sha=")
    assert "secret" not in ref
    assert_content_free({"result_ref": ref})


@pytest.mark.parametrize(
    ("budget", "expected"),
    [
        (Budget(), Limits()),
        (Budget(max_tokens=50), Limits(max_tokens=50)),
        (Budget(max_cost=2.5), Limits(max_cost=2.5)),
        (Budget(max_steps=10), Limits(max_steps=9)),  # one engine step is the worker's own
        (Budget(max_steps=1), Limits(max_steps=0)),
        (Budget(max_wall_s=40.0), Limits(max_wall_seconds=40.0)),
    ],
)
def test_limits_follow_the_engine_budget(budget, expected):
    assert limits_from_budget(budget, Limits()) == expected


def test_the_base_limits_fill_what_the_budget_leaves_unset():
    base = Limits(max_steps=7, max_cost=3.0)
    assert limits_from_budget(Budget(max_tokens=9), base) == Limits(
        max_steps=7, max_cost=3.0, max_tokens=9
    )


@pytest.mark.parametrize("bad", [0, -1, math.inf, math.nan])
def test_the_approval_timeout_must_be_none_or_positive_and_finite(bad):
    with pytest.raises(ValueError, match="approval_timeout_s"):
        BridgeConfig(InMemoryTelemetry(), bad)


def test_the_approval_timeout_has_no_default():
    with pytest.raises(TypeError):
        BridgeConfig(InMemoryTelemetry())
    assert BridgeConfig(InMemoryTelemetry(), None).approval_timeout_s is None
