"""Isolation wrappers a child run sees instead of the parent's own objects."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from harness_core.kernel.approvals import ApprovalRefused


def spec_name(spec: Mapping[str, Any]) -> str:
    return str(spec.get("name") or spec.get("function", {}).get("name", ""))


class ScopedTools:
    """Only the allow-listed tools of the parent registry are visible; nothing can widen it."""

    def __init__(self, parent, allow: Sequence[str]) -> None:
        self._parent, self._allow = parent, frozenset(allow)

    def get(self, name: str):
        return self._parent.get(name) if name in self._allow else None

    def specs(self):
        return [s for s in self._parent.specs() if spec_name(s) in self._allow]


class ChildApprovals:
    """Same store as the parent, but a child can raise requests and consume its own grants,
    never decide."""

    def __init__(self, store) -> None:
        self._store = store

    def request(self, run_id, call, actor):
        return self._store.request(run_id, call, actor)

    def status(self, request_id):
        return self._store.status(request_id)

    def consume(self, request_id, call):
        return self._store.consume(request_id, call)

    def decide(self, request_id, approver, granted):
        raise ApprovalRefused("a subagent cannot decide approvals")


class IsolatedProvider:
    """The child's model sees its own instructions and its own messages, nothing else."""

    def __init__(self, provider, instructions: str) -> None:
        self._provider, self._system = provider, {"role": "system", "content": instructions}

    def complete(self, messages, tools):
        return self._provider.complete([self._system, *messages], tools)
