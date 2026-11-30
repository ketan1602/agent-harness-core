"""Fixtures shared by the checks."""
from __future__ import annotations

from collections.abc import Awaitable


class APIConnectionError(Exception):
    """Named like the SDK error: retry policies match transient errors by class name."""


class Flaky:
    """Async handler that fails `failures` times with a transient error, then succeeds."""

    def __init__(self, failures: int = 0, error: type[Exception] = APIConnectionError) -> None:
        self.calls = 0
        self._failures = failures
        self._error = error

    async def __call__(self, request: dict) -> str:
        self.calls += 1
        if self.calls <= self._failures:
            raise self._error("simulated")
        return "ok"


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


async def expect_raises(error: type[Exception] | tuple[type[Exception], ...],
                        awaitable: Awaitable) -> None:
    try:
        await awaitable
    except error:
        return
    raise AssertionError(f"expected {error}")
