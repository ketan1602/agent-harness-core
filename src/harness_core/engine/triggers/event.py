"""Event/webhook trigger: one run per event id. A repeated delivery returns the same run."""

from dataclasses import dataclass

from harness_core.engine.models import Run
from harness_core.engine.ports import Engine
from harness_core.engine.redaction import assert_content_free

from .registry import register_trigger


@register_trigger("event")
@dataclass
class EventTrigger:
    name: str
    owner: str
    actor: str
    workflow_hash: str

    def fire(self, engine: Engine, payload: dict, caller: str | None = None, **_) -> list[Run]:
        assert_content_free(payload, "event")  # payload is never stored; reject content anyway
        event_id = payload.get("event_id")
        if not isinstance(event_id, str) or not event_id:
            raise ValueError("event payload needs a string event_id")
        run = engine.start_run(
            self.owner,
            self.actor,
            self.workflow_hash,
            dedupe_key=f"event:{self.name}:{event_id}",
            caller=caller or f"trigger:{self.name}",
        )
        return [run]
