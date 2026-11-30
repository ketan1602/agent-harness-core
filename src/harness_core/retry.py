from __future__ import annotations

import asyncio
import random
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from harness_core.logger import get_logger

if TYPE_CHECKING:
    from harness_core.schemas import HarnessConfig

logger = get_logger(__name__)


def _linear_delay(base: float, max_delay: float, attempt: int) -> float:
    return min(base * (attempt + 1), max_delay)


def _exponential_delay(base: float, max_delay: float, attempt: int) -> float:
    return min(base * (2 ** attempt), max_delay)


def _jittered_delay(base: float, max_delay: float, attempt: int) -> float:
    return min(_exponential_delay(base, max_delay, attempt) * random.uniform(0.5, 1.5), max_delay)


_STRATEGY: dict[str, Callable[[float, float, int], float]] = {
    "linear":      _linear_delay,
    "exponential": _exponential_delay,
    "jittered":    _jittered_delay,
}


class RetryPolicy:
    def __init__(self, config: HarnessConfig) -> None:
        self._config = config
        strategy = config.retry_strategy
        if strategy not in _STRATEGY:
            raise ValueError(f"Unknown retry strategy: {strategy!r}. Choose from {list(_STRATEGY)}")
        self._delay_fn = _STRATEGY[strategy]

    def is_retryable(self, error: Exception) -> bool:
        return type(error).__name__ in self._config.retryable_errors

    def delay_for_attempt(self, attempt: int) -> float:
        return self._delay_fn(
            self._config.retry_base_delay_seconds,
            self._config.retry_max_delay_seconds,
            attempt,
        )

    def max_attempts(self) -> int:
        return self._config.max_retry_attempts


async def with_retry(
    fn: Callable,
    policy: RetryPolicy,
    run_id: str,
    operation_name: str,
    *args: Any,
    **kwargs: Any,
) -> Any:
    """Execute fn with retry per policy. Returns (result, attempts_taken). Raises on exhaustion."""
    last_error: Exception | None = None
    for attempt in range(policy.max_attempts()):
        try:
            result = await fn(*args, **kwargs)
            logger.info("retry_success", run_id=run_id, operation=operation_name, attempt=attempt + 1)
            return result, attempt + 1
        except Exception as e:
            last_error = e
            if not policy.is_retryable(e):
                logger.warning("retry_not_retryable", run_id=run_id, operation=operation_name,
                               error=type(e).__name__)
                raise
            delay = policy.delay_for_attempt(attempt)
            logger.warning("retry_attempt", run_id=run_id, operation=operation_name,
                           attempt=attempt + 1, error=type(e).__name__, delay_seconds=delay)
            if attempt < policy.max_attempts() - 1:
                await asyncio.sleep(delay)
    raise last_error
