"""Small pure statistics helpers."""
from __future__ import annotations

from math import sqrt


def wilson(passed: int, total: int, z: float = 1.96) -> tuple[float | None, float | None]:
    """Wilson score interval for a binomial proportion; (None, None) when total is 0."""
    if total <= 0:
        return None, None
    p = passed / total
    denom = 1 + z * z / total
    centre = (p + z * z / (2 * total)) / denom
    half = z * sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denom
    return max(0.0, centre - half), min(1.0, centre + half)


def proportion(k: int, n: int) -> dict:
    """{"k","n","rate","ci"} for k successes in n trials (rate and ci null when n is 0)."""
    return {"k": k, "n": n, "rate": k / n if n else None, "ci": list(wilson(k, n))}
