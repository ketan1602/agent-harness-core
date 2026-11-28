from functools import partial

import pytest

from harness_core.kernel.loop import Limits
from harness_core.kernel.subagents import BudgetLedger, SubagentRefused, Usage
from tests.kernel.subagents.conc_helpers import make_parent, run_threads

PARENT = Limits(max_steps=10, max_cost=4.0, max_wall_seconds=60.0, max_tokens=100)


def ledger(**used):
    return BudgetLedger(make_parent(None, limits=PARENT, **used))


def ask(steps=3, cost=1.0, wall=10.0, tokens=30):
    return Limits(max_steps=steps, max_cost=cost, max_wall_seconds=wall, max_tokens=tokens)


def test_pool_is_the_parents_remainder_and_reservations_sum_exactly():
    lg = ledger(used_steps=1, used_cost=0.5, used_tokens=10, used_seconds=5.0)
    a, b = lg.reserve(ask()), lg.reserve(ask())
    free = lg.available()
    assert (a.limits.max_steps, b.limits.max_steps, free.max_steps) == (3, 3, 3)
    assert a.limits.max_cost + b.limits.max_cost + free.max_cost == 3.5
    assert a.limits.max_tokens + b.limits.max_tokens + free.max_tokens == 90
    assert a.limits.max_wall_seconds + b.limits.max_wall_seconds + free.max_wall_seconds == 55.0


def test_a_slice_that_does_not_fit_is_shrunk_to_what_is_left():
    lg = ledger()
    lg.reserve(ask(steps=8, cost=3.0, tokens=90))
    small = lg.reserve(ask(steps=5, cost=2.0, tokens=50)).limits
    assert (small.max_steps, small.max_cost, small.max_tokens) == (2, 1.0, 10)
    assert small.max_wall_seconds == 10.0  # that dimension fitted, so it is not shrunk


def test_refused_when_any_dimension_is_empty_and_the_pool_is_untouched():
    lg = ledger()
    lg.reserve(ask(steps=10, cost=1.0))
    before = lg.available()
    with pytest.raises(SubagentRefused):
        lg.reserve(ask())
    assert lg.available() == before
    assert ledger(used_tokens=100).available().max_tokens == 0
    with pytest.raises(SubagentRefused):
        ledger(used_tokens=100).reserve(ask())
    with pytest.raises(SubagentRefused):
        ledger().reserve(ask(steps=0))


def test_release_returns_unused_budget_to_later_reservations_only():
    lg = ledger()
    running = lg.reserve(ask(steps=6, cost=2.0, tokens=60))
    other = lg.reserve(ask(steps=6, cost=2.0, tokens=60))  # shrunk to 4 steps
    assert other.limits.max_steps == 4
    lg.release(running, Usage(steps=2, cost=0.5, tokens=10, seconds=1.0))
    assert lg.available().max_steps == 4  # 6 held - 2 used
    assert other.limits.max_steps == 4  # a child already running keeps its slice
    later = lg.reserve(ask(steps=9))
    assert later.limits.max_steps == 4
    assert lg.consumed() == Usage(steps=2, cost=0.5, tokens=10, seconds=1.0)


def test_release_without_usage_returns_nothing_and_is_fail_closed():
    lg = ledger()
    res = lg.reserve(ask(steps=4))
    lg.release(res)
    assert lg.available().max_steps == 6 and lg.consumed().steps == 4


def test_reservation_can_be_released_only_once():
    lg = ledger()
    res = lg.reserve(ask())
    lg.release(res, Usage())
    with pytest.raises(ValueError):
        lg.release(res, Usage())


def test_overshoot_is_booked_as_debt_and_repaid_before_new_slices():
    lg = ledger()
    res = lg.reserve(ask(steps=1, cost=2.0, tokens=10))
    lg.reserve(ask(steps=9, cost=2.0, tokens=90))  # takes the rest of steps, tokens, cost
    lg.release(res, Usage(steps=1, cost=2.5, tokens=14, seconds=1.0))
    assert lg.overrun() == Usage(cost=0.5, tokens=4)
    assert lg.available().max_cost == 0.0
    with pytest.raises(SubagentRefused):
        lg.reserve(ask())


def test_equal_share_and_malformed_cap():
    lg = ledger()
    share = lg.share(4)
    assert (share.max_steps, share.max_cost, share.max_tokens) == (2, 1.0, 25)
    assert lg.reserve(Limits(max_malformed=99)).limits.max_malformed == PARENT.max_malformed


def test_concurrent_reservations_never_exceed_the_pool():
    for _ in range(25):
        lg = ledger()
        got = run_threads([partial(_try, lg)] * 8)
        granted = [g for g in got if g is not None]
        assert sum(g.limits.max_steps for g in granted) == 10  # 3 + 3 + 3 + 1
        assert sum(g.limits.max_cost for g in granted) <= 4.0
        assert sum(g.limits.max_tokens for g in granted) <= 100
        assert lg.available().max_steps == 0 and len(granted) == 4


def _try(lg):
    try:
        return lg.reserve(ask(steps=3, cost=1.0, tokens=30))
    except SubagentRefused:
        return None
