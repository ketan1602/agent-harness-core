"""Conformance 8-10: cancel, deadline, budget, terminal immutability."""

import pytest

from harness_core.engine.errors import InvalidTransition
from harness_core.engine.models import Budget
from harness_core.engine.states import TERMINAL, TRANSITIONS, validate_transition
from tests.engine.conformance.helpers import do_step, start


def test_08_cancel_reaches_cancelled_and_cascades(make_engine, env):
    """Cancel flags the run; after grace it is cancelled, children too."""
    engine = make_engine(**env)
    parent = start(engine)
    child = start(engine, parent_run_id=parent.run_id, dedupe_key="c")
    engine.cancel(parent.run_id)
    env["clock"].advance(env["cancel_grace_s"] + 1)  # worker never checks
    engine.tick()
    assert engine.get_run(parent.run_id).state == "cancelled"
    assert engine.get_run(child.run_id).state == "cancelled"


def test_08_deadline_reaches_expired_and_cascades(make_engine, env):
    """The deadline timer moves the run to expired, children too."""
    engine = make_engine(**env)
    parent = start(engine, deadline_s=100)
    child = start(engine, parent_run_id=parent.run_id, dedupe_key="c")
    env["clock"].advance(101)
    engine.tick()
    assert engine.get_run(parent.run_id).state == "expired"
    assert engine.get_run(child.run_id).state == "expired"


@pytest.mark.parametrize(
    "limit,budget,usage",
    [
        ("max_tokens", Budget(max_tokens=100), {"tokens": 60}),
        ("max_cost", Budget(max_cost=1.0), {"cost": 0.6}),
        ("max_steps", Budget(max_steps=1), {}),
    ],
)
def test_09_budget_stops_run_and_records_why(make_engine, env, limit, budget, usage):
    """Crossing a limit fails the run with reason budget:<limit>."""
    engine = make_engine(**env)
    run = start(engine, budget=budget)
    lease = engine.claim("w1")
    do_step(engine, lease, "s1", [], **usage)
    do_step(engine, lease, "s2", [], **usage)
    stopped = engine.get_run(run.run_id)
    assert (stopped.state, stopped.reason) == ("failed", f"budget:{limit}")


def test_10_terminal_state_cannot_change():
    """Terminal states are immutable (checked at state-machine level)."""
    assert TERMINAL == {"succeeded", "failed", "cancelled", "expired"}
    for terminal in TERMINAL:
        assert TRANSITIONS[terminal] == frozenset()
        for target in TRANSITIONS:
            with pytest.raises(InvalidTransition):
                validate_transition(terminal, target)


def test_10b_engine_refuses_changes_to_terminal_run(make_engine, env):
    """Cancel, signal and finish do not alter a finished run."""
    engine = make_engine(**env)
    run = start(engine)
    lease = engine.claim("w1")
    engine.finish(lease.run_id, lease.epoch, "succeeded")
    engine.cancel(run.run_id)
    engine.tick()
    assert engine.get_run(run.run_id).state == "succeeded"
    with pytest.raises(InvalidTransition):
        engine.finish(lease.run_id, lease.epoch, "failed")
