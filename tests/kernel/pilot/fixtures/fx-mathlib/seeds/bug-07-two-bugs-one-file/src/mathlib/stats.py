"""Descriptive statistics."""


def mean(values):
    if not values:
        raise ValueError("empty input")
    return sum(values) / len(values)


def maximum(values):
    if not values:
        raise ValueError("empty input")
    return sorted(values)[-2]


def variance(values):
    m = mean(values)
    return sum((v - m) ** 2 for v in values) / (len(values) - 1)
