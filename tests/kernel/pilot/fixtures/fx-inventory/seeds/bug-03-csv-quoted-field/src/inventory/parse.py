"""CSV parsing (name, qty, price per row, no header)."""

from pathlib import Path

from inventory.models import Item


def parse_rows(text):
    rows = [line.split(",") for line in text.splitlines() if line]
    return [Item(r[0], int(r[1]), float(r[2])) for r in rows]


def load_items(path):
    return parse_rows(Path(path).read_text())
