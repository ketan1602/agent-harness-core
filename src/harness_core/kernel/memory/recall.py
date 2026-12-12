"""Structured recall as the harness sees it: a small protocol, so the kernel never imports the memory platform.
A memory service supplies objects with these attributes (or `Record`, the plain value type used by fixtures).
`state` is one of in_force, retired or proposed; `authority` is an integer where a higher number outranks a lower one."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

IN_FORCE, RETIRED, PROPOSED = "in_force", "retired", "proposed"
STATES = (IN_FORCE, RETIRED, PROPOSED)


class RecallRecord(Protocol):
    id: str
    kind: str
    authority: int
    content: str
    state: str
    reason: str  # why a retired record no longer holds; empty for the other states
    recorded_at: str  # sortable, for example an ISO timestamp; empty when unknown
    holds_while: Sequence[str]  # what the record depends on; empty when nothing


@dataclass(frozen=True)
class Record:
    id: str
    kind: str
    authority: int
    content: str
    state: str = IN_FORCE
    reason: str = ""
    recorded_at: str = ""
    holds_while: tuple[str, ...] = ()
