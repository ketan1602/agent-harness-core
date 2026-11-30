"""Shopping cart helpers."""


def add_to_cart(item, cart=None):
    if cart is None:
        cart = []
    cart.append(item)
    return cart


def cart_total(cart):
    return sum(i["price"] * i.get("qty", 1) for i in cart)
