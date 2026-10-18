"""Reference Runtime plane: in-memory implementations that define expected behaviour."""
from __future__ import annotations

import asyncio
import inspect
from collections.abc import Callable

RETRYABLE = ("APIConnectionError", "APITimeoutError", "RateLimitError")
_REJECTIONS = {"unknown_tool": KeyError, "tool_not_allowed": PermissionError,
               "invalid_arguments": ValueError}


class ReferenceExecution:
    """Runs a handler with bounded retries on named transient errors."""

    def __init__(self, handler: Callable, max_attempts: int = 3,
                 retryable: tuple[str, ...] = RETRYABLE, base_delay: float = 0.0) -> None:
        self._handler = handler
        self._max_attempts = max_attempts
        self._retryable = retryable
        self._base_delay = base_delay

    async def execute(self, request: dict) -> dict:
        for attempt in range(1, self._max_attempts + 1):
            try:
                return {"output": await self._handler(request), "attempts": attempt}
            except Exception as exc:
                if type(exc).__name__ not in self._retryable or attempt == self._max_attempts:
                    raise
                await asyncio.sleep(self._base_delay * 2 ** (attempt - 1))
        raise RuntimeError("max_attempts must be at least 1")


class ReferenceKnowledge:
    """Scoped keyword retrieval; every hit carries its source_id for provenance."""

    def __init__(self, records: list[dict] | None = None) -> None:
        self._records = list(records or [])

    async def retrieve(self, query: str, scope: str) -> list[dict]:
        terms = set(query.lower().split())
        return [r for r in self._records
                if r["scope"] == scope and terms & set(r["text"].lower().split())]


class ReferenceTools:
    """Identity-scoped tool dispatch with argument validation."""

    def __init__(self, grants: dict[str, set[str]]) -> None:
        self._grants = grants
        self._tools: dict[str, tuple[Callable, tuple[str, ...]]] = {}

    def register(self, name: str, fn: Callable, required: tuple[str, ...] = ()) -> None:
        self._tools[name] = (fn, required)

    async def check(self, tool: str, arguments: dict, identity: str) -> dict:
        """Authorise and validate a call without executing it."""
        if tool not in self._tools:
            return {"allowed": False, "reason": f"unknown_tool:{tool}"}
        if tool not in self._grants.get(identity, set()):
            return {"allowed": False, "reason": f"tool_not_allowed:{tool}"}
        missing = [a for a in self._tools[tool][1] if a not in arguments]
        if missing:
            return {"allowed": False, "reason": f"invalid_arguments:{','.join(missing)}"}
        try:
            inspect.signature(self._tools[tool][0]).bind(**arguments)
        except TypeError as exc:
            return {"allowed": False, "reason": f"invalid_arguments:{exc}"}
        return {"allowed": True, "reason": "allowed"}

    async def invoke(self, tool: str, arguments: dict, identity: str):
        verdict = await self.check(tool, arguments, identity)
        if not verdict["allowed"]:
            raise _REJECTIONS[verdict["reason"].partition(":")[0]](verdict["reason"])
        result = self._tools[tool][0](**arguments)
        return await result if inspect.isawaitable(result) else result


class ReferenceOrchestration:
    def __init__(self, needs_approval: Callable[[dict], bool] = lambda request: False) -> None:
        self._needs_approval = needs_approval
        self._checkpoints: dict[str, dict] = {}

    async def route(self, request: dict) -> str:
        return "approval" if self._needs_approval(request) else "default"

    async def checkpoint(self, run_id: str, state: dict) -> None:
        self._checkpoints[run_id] = dict(state)

    async def load_checkpoint(self, run_id: str) -> dict | None:
        return self._checkpoints.get(run_id)
