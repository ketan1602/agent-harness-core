"""In-memory RunPayloads for tests and local development: one process, not durable."""

from harness_core.kernel.loop import InMemoryCheckpointStore
from harness_core.kernel.protocols import CheckpointStore

from .payloads import Capabilities, CapabilityFactory


class InMemoryPayloads:
    def __init__(self, factory: CapabilityFactory, store: CheckpointStore | None = None) -> None:
        self._factory = factory
        self._store = store if store is not None else InMemoryCheckpointStore()
        self._tasks: dict[str, str] = {}

    def put_task(self, run_id: str, task: str) -> None:
        self._tasks[run_id] = task

    def task(self, run_id: str) -> str:
        try:
            return self._tasks[run_id]
        except KeyError:
            raise LookupError(f"no task stored for run {run_id}") from None

    def capabilities(self, run_id: str) -> Capabilities:
        return self._factory(run_id)

    def checkpoints(self, run_id: str) -> CheckpointStore:
        return self._store
