"""Stock filters."""


def filter_low_stock(items, threshold):
    return [i for i in items if i.qty <= threshold]
