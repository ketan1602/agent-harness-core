"""Directory-backed RunPayloads: task files plus the kernel's file checkpoint store.

Layout under `root`: `tasks/<run_id>.json` and `checkpoints/<run_id>/...`. Writes are atomic
(see kernel.fsutil) and run ids are validated, so a run id can never leave the root.
Single-writer by design, like the kernel file stores; every worker must see the same root.
"""

import json
from pathlib import Path

from harness_core.kernel.fsutil import atomic_write, safe_path
from harness_core.kernel.loop import FileCheckpointStore
from harness_core.kernel.protocols import CheckpointStore

from .payloads import Capabilities, CapabilityFactory


class DirectoryPayloads:
    def __init__(self, root: str | Path, factory: CapabilityFactory) -> None:
        self._tasks = Path(root) / "tasks"
        self._store = FileCheckpointStore(Path(root) / "checkpoints")
        self._factory = factory

    def put_task(self, run_id: str, task: str) -> None:
        atomic_write(safe_path(self._tasks, run_id), json.dumps({"task": task}))

    def task(self, run_id: str) -> str:
        try:
            return json.loads(safe_path(self._tasks, run_id).read_text())["task"]
        except FileNotFoundError:
            raise LookupError(f"no task stored for run {run_id}") from None

    def capabilities(self, run_id: str) -> Capabilities:
        return self._factory(run_id)

    def checkpoints(self, run_id: str) -> CheckpointStore:
        return self._store
