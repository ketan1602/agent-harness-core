"""The "governed" layout: recall laid out by standing, not as a flat list.

Sections: in force (most authoritative first, authority shown); no longer holds (content and the reason it was
retired); proposals not yet decided; statements from sources with no authority (capped, most recent). It states
the authority order and never states what to decide. A proposal is never placed in force, whatever its state says."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

from harness_core.kernel.memory.layouts import register_layout
from harness_core.kernel.memory.recall import PROPOSED, RETIRED, STATES, RecallRecord

DEFAULT_NOTE = "a higher authority number outranks a lower one; a proposal decides nothing until it is decided."
_NONE = "  (none)"


def _line(r: RecallRecord, tail: str = "") -> str:
    when = f", {r.recorded_at}" if r.recorded_at else ""
    holds = f"; holds while {', '.join(r.holds_while)}" if r.holds_while else ""
    return f'  - {r.id}, a {r.kind}, authority {r.authority}{when}{holds}: "{r.content}"{tail}'


def _retired_line(r: RecallRecord) -> str:
    return _line(r, f" ({r.reason or 'no reason recorded'})")


def _section(
    title: str, records: Sequence[RecallRecord], line: Callable[[RecallRecord], str] = _line
) -> list[str]:
    return [title, *([line(r) for r in records] or [_NONE]), ""]


def _split(
    records: Sequence[RecallRecord], min_authority: int, proposal_kinds: Sequence[str]
) -> dict[str, list]:
    parts: dict[str, list] = {"force": [], "gone": [], "proposed": [], "low": []}
    for r in records:
        if r.state not in STATES:
            raise ValueError(f"unknown recall state: {r.state!r}")
        is_proposal = r.state == PROPOSED or r.kind in proposal_kinds
        key = (
            "gone"
            if r.state == RETIRED
            else "low"
            if r.authority < min_authority
            else "proposed"
            if is_proposal
            else "force"
        )
        parts[key].append(r)
    parts["force"].sort(key=lambda r: -r.authority)  # stable: equal authority keeps the input order
    parts["low"].sort(key=lambda r: r.recorded_at, reverse=True)
    return parts


@register_layout("governed")
def governed(
    records: Sequence[RecallRecord],
    *,
    title: str = "What governed memory holds",
    authority_note: str = DEFAULT_NOTE,
    cap: int = 3,
    min_authority: int = 1,
    proposal_kinds: Sequence[str] = ("proposal",),
    **_: Any,
) -> str:
    p = _split(records, min_authority, proposal_kinds)
    low_title = (
        f"STATEMENTS FROM SOURCES WITH NO AUTHORITY, most recent {cap} (information, not intent):"
    )
    return "\n".join(
        [
            f"{title}. Authority order: {authority_note}",
            "",
            *_section("IN FORCE (most authoritative first):", p["force"]),
            *_section("NO LONGER HOLDS (retired; the reason is stated):", p["gone"], _retired_line),
            *_section("PROPOSALS NOT YET DECIDED:", p["proposed"]),
            *_section(low_title, p["low"][:cap]),
        ]
    ).rstrip()
