"""Registry of memory layouts. A layout turns structured recall records into the text of one memory block (the
caller wraps it as untrusted data). Every layout takes `(records, **options)` and absorbs options it does not use,
so callers can pass the full set to any of them. A new layout adds a module and a registration, never a branch here."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

from harness_core.kernel.memory.recall import RecallRecord

Layout = Callable[..., str]
_LAYOUTS: dict[str, Layout] = {}


def register_layout(name: str) -> Callable[[Layout], Layout]:
    def add(fn: Layout) -> Layout:
        if name in _LAYOUTS:
            raise ValueError(f"memory layout already registered: {name}")
        _LAYOUTS[name] = fn
        return fn

    return add


def get_layout(name: str) -> Layout:
    try:
        return _LAYOUTS[name]
    except KeyError:
        raise ValueError(
            f"unknown memory layout {name!r}; registered: {sorted(_LAYOUTS)}"
        ) from None


def render_records(name: str, records: Sequence[RecallRecord], **options: Any) -> str:
    """The block text for these records, or an empty string when there are none."""
    return get_layout(name)(records, **options) if records else ""
