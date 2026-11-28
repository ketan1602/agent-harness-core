"""Durable approvals: InMemoryApprovals semantics persisted as one JSON file per request.

Single use, hash-bound, no self-approval; a new process sees the same pending, granted, denied or
consumed state. Single-writer: no cross-process locking.
"""

from __future__ import annotations

import itertools
import uuid
from collections.abc import Iterator, MutableMapping
from pathlib import Path

from harness_core.kernel.approvals.memory import InMemoryApprovals
from harness_core.kernel.contracts import ApprovalRequest
from harness_core.kernel.fsutil import atomic_write, safe_path


class _RequestDir(MutableMapping):
    def __init__(self, root: Path) -> None:
        self._root = root

    def __getitem__(self, key: str) -> ApprovalRequest:
        try:
            return ApprovalRequest.model_validate_json(safe_path(self._root, key).read_text())
        except FileNotFoundError:
            raise KeyError(key) from None

    def __setitem__(self, key: str, value: ApprovalRequest) -> None:
        atomic_write(safe_path(self._root, key), value.model_dump_json())

    def __delitem__(self, key: str) -> None:
        safe_path(self._root, key).unlink()

    def __iter__(self) -> Iterator[str]:
        return (p.stem for p in self._root.glob("*.json"))

    def __len__(self) -> int:
        return sum(1 for _ in self)


class FileApprovals(InMemoryApprovals):
    def __init__(self, root: str | Path) -> None:
        super().__init__()
        self._reqs = _RequestDir(Path(root))
        # unique across processes, unlike a counter
        self._ids = (uuid.uuid4().hex[:12] for _ in itertools.count())
