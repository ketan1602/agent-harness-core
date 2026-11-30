"""Helpers that read the harness's own read-back (`harness_state`) out of run records."""
from __future__ import annotations

import json


def entry(rec: dict, key: str) -> dict | None:
    """The snapshot entry for one capability, or None for an older record without a snapshot."""
    return ((rec.get("harness_state") or {}).get(key)) or None


def observed_classes(recs: list[dict], key: str) -> list[str]:
    return sorted({e["class"] for r in recs if (e := entry(r, key))})


def state_fields(recs: list[dict], key: str) -> list[str]:
    """The snapshot sub-keys seen for a capability, across all records."""
    names: set[str] = set()
    for r in recs:
        e = entry(r, key)
        if e and isinstance(e.get("state"), dict):
            names.update(e["state"])
    return sorted(names)


def example(recs: list[dict], key: str):
    """The first record's read-back for a capability, so a reader can see what was read."""
    return next((e.get("state") for r in recs if (e := entry(r, key))), None)


def unreadable_reason(recs: list[dict], key: str) -> str | None:
    for r in recs:
        e = entry(r, key)
        if e and e.get("readable") is False:
            return e.get("why") or "the capability contract offers no read-back"
    return None


def compare_state(key: str, recs: dict[str, dict], frameworks: list[str]) -> set[str]:
    """Snapshot sub-keys whose read-back differs between frameworks that made the same decision.
    Frameworks lacking a snapshot are skipped: they have no state to compare."""
    states = {f: e["state"] for f in frameworks
              if (e := entry(recs[f], key)) and isinstance(e.get("state"), dict)}
    if len(states) < 2:
        return set()
    names = {n for s in states.values() for n in s}
    return {f"state.{n}" for n in names
            if len({json.dumps(s.get(n), sort_keys=True) for s in states.values()}) > 1}
