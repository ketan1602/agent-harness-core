from inventory.filters import filter_low_stock
from inventory.models import Item


def test_low_stock_excludes_threshold():
    items = [Item("a", 2, 1.0), Item("b", 5, 1.0), Item("c", 10, 1.0)]
    assert [i.name for i in filter_low_stock(items, 5)] == ["a"]
