from mathlib.pricing import apply_discount, average_price, bulk_price, member_price


def test_discounts():
    assert apply_discount(100, 10) == 90.0
    assert bulk_price(10, 5, 20) == 40.0
    assert member_price(19.99, 15) == 16.99


def test_average_price():
    assert average_price([1, 2, 4]) == 2.33
