# Adapted from agent-harness-core v1.5.1, src/harness_core/retry.py (sync, injectable sleep,
# retry-after, class-based retryability).
"""Retry only retryable error classes, with capped exponential backoff."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from time import sleep as _sleep
from typing import TypeVar

from harness_core.kernel.provider.errors import ProviderError
from harness_core.logger import get_logger

log = get_logger(__name__)
T = TypeVar("T")


@dataclass(frozen=True)
class RetryPolicy:
    max_attempts: int = 4
    base_delay: float = 1.0
    max_delay: float = 30.0
    sleep: Callable[[float], None] = field(default=_sleep, repr=False)

    def delay(self, attempt: int, error: ProviderError) -> float:
        backoff = min(self.base_delay * (2**attempt), self.max_delay)
        if error.retry_after is None:
            return backoff
        return min(error.retry_after, self.max_delay)


def with_retry(fn: Callable[[], T], policy: RetryPolicy) -> T:
    for attempt in range(policy.max_attempts):
        try:
            return fn()
        except ProviderError as error:
            last = attempt == policy.max_attempts - 1
            if not error.retryable or last:
                log.warning(
                    "provider_call_failed",
                    kind=error.kind,
                    status=error.status,
                    attempt=attempt + 1,
                    retried=error.retryable,
                )
                raise
            delay = policy.delay(attempt, error)
            log.warning(
                "provider_retry",
                kind=error.kind,
                status=error.status,
                attempt=attempt + 1,
                delay_seconds=delay,
            )
            policy.sleep(delay)
    raise AssertionError("max_attempts must be >= 1")
