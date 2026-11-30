import pytest

from mathlib.calc import add, compute_tax, divide, subtract


def test_add():
    assert add(2, 3) == 5
    assert add(-1, 1) == 0


def test_subtract():
    assert subtract(5, 3) == 2


def test_divide():
    assert divide(6, 3) == 2
    with pytest.raises(ZeroDivisionError):
        divide(1, 0)


def test_compute_tax():
    assert compute_tax(100, 0.2) == 20.0
