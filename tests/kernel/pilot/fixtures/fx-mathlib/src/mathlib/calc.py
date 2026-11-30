"""Basic arithmetic and tax."""


def add(a, b):
    return a + b


def subtract(a, b):
    return a - b


def divide(a, b):
    if b == 0:
        raise ZeroDivisionError("division by zero")
    return a / b


def compute_tax(amount, rate):
    """Tax owed on amount at rate (0.2 means 20 percent), rounded to cents."""
    return round(amount * rate, 2)
