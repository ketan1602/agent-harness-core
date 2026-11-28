"""Trigger registry: kind -> trigger class. A new kind adds a file and a registration."""

from typing import Protocol

from harness_core.engine.models import Run
from harness_core.engine.ports import Engine


class Trigger(Protocol):
    name: str

    def fire(self, engine: Engine, **kw) -> list[Run]:
        """Create runs through engine.start_run with a dedupe key. Holds no run state."""
        ...


_KINDS: dict[str, type] = {}


def register_trigger(kind: str):
    def deco(cls):
        if kind in _KINDS:
            raise ValueError(f"trigger kind {kind!r} already registered")
        _KINDS[kind] = cls
        return cls

    return deco


def build_trigger(spec: dict) -> Trigger:
    """spec = {"kind": ..., **constructor args}."""
    args = dict(spec)
    kind = args.pop("kind", None)
    if kind not in _KINDS:
        raise ValueError(f"unknown trigger kind {kind!r}; known: {sorted(_KINDS)}")
    return _KINDS[kind](**args)
