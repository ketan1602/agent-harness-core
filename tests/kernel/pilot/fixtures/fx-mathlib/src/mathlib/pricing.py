"""Discounted prices."""

from mathlib.stats import mean


def apply_discount(price, pct):
    return round(price - price * pct / 100, 2)


def bulk_price(unit, qty, pct):
    return round(unit * qty - unit * qty * pct / 100, 2)


def member_price(price, pct):
    return round(price - price * pct / 100, 2)


def average_price(prices):
    return round(mean(prices), 2)
