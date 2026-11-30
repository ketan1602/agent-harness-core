"""CSV parsing (name, qty, price per row, no header)."""

import csv
import io
from pathlib import Path

from inventory.models import Item


def parse_rows(text):
    return [Item(r[0], int(r[1]), float(r[2])) for r in csv.reader(io.StringIO(text)) if r]


def load_items(path):
    return parse_rows(Path(path).read_text())
