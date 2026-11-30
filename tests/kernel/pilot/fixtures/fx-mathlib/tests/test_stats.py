import pytest

from mathlib.stats import maximum, mean, variance


def test_mean():
    assert mean([1, 2, 3]) == 2


def test_mean_empty():
    with pytest.raises(ValueError):
        mean([])


def test_maximum():
    assert maximum([3, 9, 4]) == 9


def test_variance():
    assert variance([2, 4, 4, 4, 5, 5, 7, 9]) == 4
