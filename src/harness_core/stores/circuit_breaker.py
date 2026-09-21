from __future__ import annotations

from harness_core.logger import get_logger
from harness_core.stores.base import CircuitBreakerBase

logger = get_logger(__name__)

_DEFAULT_THRESHOLD = 5
_DEFAULT_COOLDOWN_SECONDS = 60
_KEY_PREFIX = "harness:cb:"


class CircuitOpenError(Exception):
    pass


class NullCircuitBreaker(CircuitBreakerBase):
    async def record_success(self, key: str) -> None:
        pass

    async def record_failure(self, key: str) -> None:
        pass

    async def is_open(self, key: str) -> bool:
        return False

    async def ready(self) -> bool:
        return True


class RedisCircuitBreaker(CircuitBreakerBase):
    def __init__(
        self,
        redis_url: str,
        threshold: int = _DEFAULT_THRESHOLD,
        cooldown_seconds: int = _DEFAULT_COOLDOWN_SECONDS,
    ) -> None:
        self._url = redis_url
        self._threshold = threshold
        self._cooldown = cooldown_seconds
        self._client = None

    async def _get_client(self):
        if self._client is None:
            import redis.asyncio as redis
            self._client = redis.from_url(self._url, decode_responses=True)
        return self._client

    async def record_success(self, key: str) -> None:
        client = await self._get_client()
        await client.delete(f"{_KEY_PREFIX}{key}")
        logger.info("circuit_breaker_reset", key=key)

    async def record_failure(self, key: str) -> None:
        client = await self._get_client()
        redis_key = f"{_KEY_PREFIX}{key}"
        count = await client.incr(redis_key)
        await client.expire(redis_key, self._cooldown)
        logger.warning("circuit_breaker_failure", key=key, failure_count=count,
                       threshold=self._threshold)

    async def is_open(self, key: str) -> bool:
        client = await self._get_client()
        val = await client.get(f"{_KEY_PREFIX}{key}")
        if val is None:
            return False
        return int(val) >= self._threshold

    async def ready(self) -> bool:
        try:
            client = await self._get_client()
            await client.ping()
            return True
        except Exception:  # noqa: BLE001
            return False
