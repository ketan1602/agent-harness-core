"""Inventory records."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Item:
    name: str
    qty: int
    price: float
