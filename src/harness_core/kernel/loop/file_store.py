"""File-backed checkpoint store usable without a database. Atomic writes and key validation come from fsutil."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from harness_core.kernel.fsutil import atomic_write, safe_path


class FileCheckpointStore:
    """CheckpointStore port over a directory. Same contract as InMemoryCheckpointStore; survives process death."""

    def __init__(self, root: str | Path) -> None:
        self._root = Path(root)

    def put(self, key: str, payload: dict[str, Any]) -> None:
        atomic_write(safe_path(self._root, key), json.dumps(payload, default=str))

    def get(self, key: str) -> dict[str, Any]:
        return json.loads(safe_path(self._root, key).read_text())

    def latest(self, run_id: str) -> str | None:
        folder = safe_path(self._root, f"{run_id}/state/x").parent
        nums = (
            [int(p.stem) for p in folder.glob("*.json") if p.stem.isdigit()]
            if folder.is_dir()
            else []
        )
        return f"{run_id}/state/{max(nums)}" if nums else None
