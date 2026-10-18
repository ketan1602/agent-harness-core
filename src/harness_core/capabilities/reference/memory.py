"""Reference Memory: scoped episodic memory with expiry and consolidation."""
from __future__ import annotations

import time
from collections.abc import Callable
from uuid import uuid4


class ReferenceMemory:
    """Episodic items expire after `ttl_seconds`. When a scope holds more than `max_items`, the
    oldest are folded into one long-term summary per scope. Summaries do not expire.
    """

    def __init__(self, ttl_seconds: float | None = None, max_items: int | None = None,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self._ttl = ttl_seconds
        self._max_items = max_items
        self._clock = clock
        self._items: list[dict] = []
        self._summaries: dict[str, str] = {}

    async def remember(self, experience: dict, scope: str) -> str:
        item_id = uuid4().hex
        self._items.append({"id": item_id, "scope": scope, "experience": experience,
                            "at": self._clock()})
        self._expire()
        self._consolidate(scope)
        return item_id

    async def recall(self, query: str, scope: str) -> list[dict]:
        self._expire()
        pool = [m for m in self._items if m["scope"] == scope]
        if scope in self._summaries:
            pool.append({"id": f"summary:{scope}", "scope": scope, "consolidated": True,
                         "experience": {"summary": self._summaries[scope]}})
        return [m for m in pool if query.lower() in str(m["experience"]).lower()]

    def _expire(self) -> None:
        if self._ttl is not None:
            cutoff = self._clock() - self._ttl
            self._items = [m for m in self._items if m["at"] >= cutoff]

    def _consolidate(self, scope: str) -> None:
        if self._max_items is None:
            return
        scoped = [m for m in self._items if m["scope"] == scope]
        while len(scoped) > self._max_items:
            oldest = scoped.pop(0)
            self._items.remove(oldest)
            folded = [self._summaries.get(scope, ""), str(oldest["experience"])]
            self._summaries[scope] = "; ".join(part for part in folded if part)
