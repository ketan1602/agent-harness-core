"""Wilson interval against known values."""
from __future__ import annotations

import pytest

from harness_core.measure.stats import proportion, wilson


def test_wilson_known_values():
    assert wilson(0, 10) == pytest.approx((0.0, 0.27754), abs=1e-4)
    assert wilson(10, 10) == pytest.approx((0.72246, 1.0), abs=1e-4)
    assert wilson(5, 10) == pytest.approx((0.23659, 0.76341), abs=1e-4)


def test_wilson_empty_is_none():
    assert wilson(0, 0) == (None, None)
    assert proportion(0, 0) == {"k": 0, "n": 0, "rate": None, "ci": [None, None]}
