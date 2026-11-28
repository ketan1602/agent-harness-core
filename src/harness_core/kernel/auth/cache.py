"""A single-entry token cache with single-flight refresh. The lock is held across the fetch, so
concurrent callers of an expired entry produce exactly one request and share its result."""

from __future__ import annotations

import threading
from collections.abc import Callable

from harness_core.kernel.auth.grant import Grant


class TokenCache:
    def __init__(self, skew: float, clock: Callable[[], float]) -> None:
        if skew < 0:
            raise ValueError("skew must be >= 0")
        self._skew, self._clock = skew, clock
        self._lock = threading.Lock()
        self._key: str | None = None
        self._token, self._expires_at = "", 0.0

    def get(self, key: str, fetch: Callable[[], Grant]) -> str:
        """The cached token for `key`, fetching when absent, for another key, or near expiry."""
        with self._lock:
            started = self._clock()
            if self._key != key or started >= self._expires_at - self._skew:
                grant = fetch()
                self._key, self._token = key, grant.access_token
                self._expires_at = started + grant.lifetime
            return self._token
