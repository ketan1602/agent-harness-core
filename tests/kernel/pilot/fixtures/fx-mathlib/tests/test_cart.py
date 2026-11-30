from mathlib.cart import add_to_cart, cart_total


def test_carts_are_independent():
    a = add_to_cart({"price": 1})
    b = add_to_cart({"price": 2})
    assert a is not b
    assert len(b) == 1


def test_total():
    assert cart_total([{"price": 2, "qty": 3}, {"price": 1}]) == 7
