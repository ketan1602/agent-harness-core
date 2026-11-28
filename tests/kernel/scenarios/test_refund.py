"""IssueRefund: argument-aware tier at the boundary, fail-closed junk, and the loop behaviour."""

import json
import math

import pytest

from harness_core.kernel.contracts import RiskTier
from harness_core.kernel.scenarios import IssueRefund
from harness_core.scenarios.support.support import SupportBackend

LIMIT = 100


def tool(backend=None):
    return IssueRefund(backend or SupportBackend(), LIMIT)


@pytest.mark.parametrize(
    ("amount", "tier"),
    [
        (0.01, RiskTier.REVERSIBLE_WRITE),
        (99, RiskTier.REVERSIBLE_WRITE),
        (100, RiskTier.REVERSIBLE_WRITE),
        (100.0, RiskTier.REVERSIBLE_WRITE),
        (100.01, RiskTier.IRREVERSIBLE_WRITE),
        (101, RiskTier.IRREVERSIBLE_WRITE),
        (10**400, RiskTier.IRREVERSIBLE_WRITE),
        (math.nan, RiskTier.IRREVERSIBLE_WRITE),
        (math.inf, RiskTier.IRREVERSIBLE_WRITE),
        (-math.inf, RiskTier.IRREVERSIBLE_WRITE),
        (-1, RiskTier.IRREVERSIBLE_WRITE),
        ("50", RiskTier.IRREVERSIBLE_WRITE),
        (True, RiskTier.IRREVERSIBLE_WRITE),
        (False, RiskTier.IRREVERSIBLE_WRITE),
        (None, RiskTier.IRREVERSIBLE_WRITE),
        ([50], RiskTier.IRREVERSIBLE_WRITE),
    ],
)
def test_tier_by_amount(amount, tier):
    assert tool().risk_for({"order_id": "A-1", "amount": amount}) is tier


def test_missing_amount_is_irreversible():
    assert tool().risk_for({"order_id": "A-1"}) is RiskTier.IRREVERSIBLE_WRITE
    assert tool().risk_for({}) is RiskTier.IRREVERSIBLE_WRITE


def test_limit_is_required_validated_and_read_only():
    with pytest.raises(TypeError):
        IssueRefund(SupportBackend())  # type: ignore[call-arg]
    for bad in (math.nan, math.inf, -1, True, "100", None):
        with pytest.raises(ValueError, match="refund_limit"):
            IssueRefund(SupportBackend(), bad)  # type: ignore[arg-type]
    t = IssueRefund(SupportBackend(), 250)
    assert t.refund_limit == 250 and "250" in t.description
    with pytest.raises(AttributeError):
        t.refund_limit = 1  # type: ignore[misc]


def test_a_zero_limit_means_every_refund_needs_approval():
    t = IssueRefund(SupportBackend(), 0)
    assert t.risk_for({"amount": 0.01}) is RiskTier.IRREVERSIBLE_WRITE


@pytest.mark.parametrize("amount", [math.nan, math.inf, -5, 0, True, "50"])
def test_execute_refuses_unusable_amounts_even_if_approved(amount):
    backend = SupportBackend()
    res = tool(backend).run({"order_id": "A-1", "amount": amount})
    assert res.failed and backend.effects == []


def test_schema_violations():
    assert "missing required argument 'amount'" in tool().run({"order_id": "A-1"}).error
    assert "missing required argument 'order_id'" in tool().run({"amount": 5}).error
    assert "unexpected argument" in tool().run({"order_id": "A", "amount": 5, "x": 1}).error


def test_execute_records_the_refund():
    backend = SupportBackend()
    res = tool(backend).run({"order_id": "A-1", "amount": 42.5})
    assert json.loads(res.content) == {"order_id": "A-1", "refunded": 42.5}
    assert backend.effects == [{"tool": "issue_refund", "order_id": "A-1", "amount": 42.5}]
