"""What an activity sees: ids, the idempotency key, and a cancellation flag. No engine handle."""

import threading
from dataclasses import dataclass, field


@dataclass(frozen=True)
class ActivityResult:
    result_ref: str
    tokens: int = 0
    cost: float = 0.0


@dataclass(frozen=True)
class StepContext:
    run_id: str
    owner: str
    actor: str
    epoch: int
    attempt: int
    idempotency_key: str
    cancelled: threading.Event = field(default_factory=threading.Event)

    @property
    def trace_id(self) -> str:
        return self.run_id
