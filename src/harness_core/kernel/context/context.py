"""Stateful Context (protocol view) over a message list: goal and approval protections are queryable after compaction."""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from typing import Any

from harness_core.kernel.context.compactor import CompactionStats, Compactor


class Context:
    def __init__(
        self,
        messages: list[Any] | None = None,
        compactor: Compactor | None = None,
        pending: Collection[str] = (),
        granted: Collection[str] = (),
        checkpoints: Collection[str] = (),
        instructions: str | None = None,
    ) -> None:
        self._instructions = instructions  # system-prompt hook: prepended on read, never stored, so goal and compaction are untouched
        self._messages = messages if messages is not None else []
        self._compactor = compactor or Compactor()
        self._pending, self._granted, self._checkpoints = (
            set(pending),
            set(granted),
            tuple(checkpoints),
        )
        self._goal = str(self._messages[0]["content"]) if self._messages else None
        self.last_stats: CompactionStats | None = None

    def add(self, message: Mapping[str, Any]) -> None:
        if not self._messages:
            self._goal = str(message["content"])
        self._messages.append(message)

    def messages(self) -> Sequence[Mapping[str, Any]]:
        head = ({"role": "system", "content": self._instructions},) if self._instructions else ()
        return (*head, *self._messages)

    def compact(self) -> None:
        self.last_stats = self._compactor.compact(self._messages, self._pending | self._granted)

    @property
    def has_goal(self) -> bool:
        return (
            bool(self._messages)
            and self._messages[0].get("role") == "user"
            and str(self._messages[0]["content"]) == self._goal
        )

    @property
    def has_pending_approvals(self) -> bool:
        ids = {c["id"] for m in self._messages for c in m.get("tool_calls") or ()}
        return bool(self._pending) and self._pending <= ids

    @property
    def has_checkpoints(self) -> bool:
        return bool(self._checkpoints)
