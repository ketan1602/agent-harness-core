from inventory.models import Item
from inventory.parse import load_items, parse_rows


def test_simple_rows():
    assert parse_rows("bolt,10,0.25\nnut,5,0.1\n") == [Item("bolt", 10, 0.25), Item("nut", 5, 0.1)]


def test_quoted_comma():
    assert parse_rows('"Widget, large",3,2.50\n') == [Item("Widget, large", 3, 2.5)]


def test_load_items(tmp_path):
    p = tmp_path / "items.csv"
    p.write_text("bolt,10,0.25\n")
    assert load_items(p) == [Item("bolt", 10, 0.25)]
