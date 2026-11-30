from unittest.mock import AsyncMock

import pytest

from harness_core.retry import RetryPolicy, with_retry
from harness_core.schemas import HarnessConfig


class RateLimitError(Exception):
    pass


@pytest.fixture
def policy():
    cfg = HarnessConfig(
        max_retry_attempts=3,
        retry_strategy="exponential",
        retry_base_delay_seconds=0.01,
        retry_max_delay_seconds=0.1,
        retryable_errors=["RateLimitError"],
    )
    return RetryPolicy(cfg)


async def test_retryable_error_retries_up_to_max(policy):
    fn = AsyncMock(side_effect=RateLimitError("rate limit"))
    with pytest.raises(RateLimitError):
        await with_retry(fn, policy, "run-1", "op")
    assert fn.call_count == policy.max_attempts()


async def test_non_retryable_error_does_not_retry(policy):
    fn = AsyncMock(side_effect=ValueError("not retryable"))
    with pytest.raises(ValueError):
        await with_retry(fn, policy, "run-1", "op")
    assert fn.call_count == 1


async def test_success_on_second_attempt_returns_result(policy):
    fn = AsyncMock(side_effect=[RateLimitError("rate"), "result"])
    result, attempts = await with_retry(fn, policy, "run-1", "op")
    assert result == "result"
    assert attempts == 2


async def test_exhausted_retries_raises_last_error(policy):
    fn = AsyncMock(side_effect=RateLimitError("rate limit"))
    with pytest.raises(RateLimitError):
        await with_retry(fn, policy, "run-1", "op")


def test_exponential_delays_are_increasing(policy):
    delays = [policy.delay_for_attempt(i) for i in range(3)]
    assert delays[0] < delays[1] < delays[2]
