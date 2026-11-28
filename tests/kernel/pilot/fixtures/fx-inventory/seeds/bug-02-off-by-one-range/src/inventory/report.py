"""Plain-text report."""

from inventory.parse import load_items


def build_report(items):
    return [f"{i.name}: {i.qty} @ {i.price:.2f}" for i in items[:-1]]


def report_file(path):
    return build_report(load_items(path))
