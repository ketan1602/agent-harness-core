"""Timer trigger: one run per interval slot. Idempotent across replicas via the dedupe key."""

from dataclasses import dataclass

from harness_core.engine.models import Run
from harness_core.engine.ports import Engine

from .registry import register_trigger


@register_trigger("timer")
@dataclass
class TimerTrigger:
    name: str
    owner: str
    actor: str
    workflow_hash: str
    interval_s: float

    def fire(self, engine: Engine, now: float, **_) -> list[Run]:
        slot = int(now // self.interval_s)
        run = engine.start_run(
            self.owner,
            self.actor,
            self.workflow_hash,
            dedupe_key=f"timer:{self.name}:{slot}",
            caller=f"trigger:{self.name}",
        )
        return [run]
