from inventory.models import Item
from inventory.report import build_report, report_file


def test_report_lists_every_item():
    items = [Item("a", 1, 1.0), Item("b", 2, 2.0), Item("c", 3, 3.5)]
    assert build_report(items) == ["a: 1 @ 1.00", "b: 2 @ 2.00", "c: 3 @ 3.50"]


def test_report_file(tmp_path):
    p = tmp_path / "items.csv"
    p.write_text("bolt,10,0.25\n")
    assert report_file(p) == ["bolt: 10 @ 0.25"]
