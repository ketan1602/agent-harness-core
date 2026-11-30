"""Embedded-state inventory: for each capability, does the harness hold the same state whichever
framework produced the decision? Only frameworks that made the same harnessed decision are compared."""
from __future__ import annotations

import json
from collections import defaultdict
from datetime import UTC, datetime

from harness_core.capabilities.model import CAPABILITIES
from harness_core.measure import inventory_state as st
from harness_core.measure.inventory_spec import IGNORED_KEYS, ITEMS, LEGACY_FIELDS
from harness_core.scenarios.support.capabilities_map import NOT_EXERCISED, applies


def _clean(value):
    if isinstance(value, dict):
        return {k: _clean(v) for k, v in value.items() if k not in IGNORED_KEYS}
    if isinstance(value, list):
        return [_clean(v) for v in value]
    return value


def _field(record: dict, name: str):
    value = record.get(name)
    if name == "events":
        return [e.get("name") if isinstance(e, dict) else e for e in value or []]
    if name == "verdict":
        return {k: value.get(k) for k in ("passed", "mismatches")} if value else None
    return _clean(value)


NO_DECISION = "no-decision"


def decision_key(record: dict) -> str | None:
    """Which decision a record's artifacts follow from. A run the harness stopped before the model
    was consulted has no decision, and that is the same for every framework."""
    if record.get("error"):
        return None
    decision = record.get("decision")
    if not decision:
        return NO_DECISION
    return json.dumps([decision.get("tool"), decision.get("arguments")], sort_keys=True)


def token_differences(units: dict[tuple, dict[str, dict]]) -> list[dict]:
    """Cases where frameworks that made the same decision reported different token counts. Tokens
    feed the harness's budget check, so this is the one place a framework reaches harness state."""
    found = []
    for (case, _repeat), recs in sorted(units.items()):
        by_decision: dict[str, dict[str, int]] = defaultdict(dict)
        for fw, rec in recs.items():
            key = decision_key(rec)
            if key not in (None, NO_DECISION):
                by_decision[key][fw] = rec["decision"].get("tokens")
        found += [{"case": case, "tokens": dict(sorted(t.items()))} for t in by_decision.values()
                  if len(t) >= 2 and len(set(t.values())) > 1]
    return found


def _units(runs: dict[str, dict]) -> dict[tuple, dict[str, dict]]:
    units: dict[tuple, dict[str, dict]] = defaultdict(dict)
    for framework, run in runs.items():
        for rec in run.get("cases", []):
            units[(rec["case"], rec.get("repeat", 0))][framework] = rec
    return units


def _compare(key: str, recs: dict[str, dict]) -> tuple[str, list[str], list[str]]:
    """Return (outcome, differing fields, frameworks) for one case and one capability."""
    groups: dict[str, list[str]] = defaultdict(list)
    for fw, rec in recs.items():
        dk = decision_key(rec)
        if dk is not None:
            groups[dk].append(fw)
    shared = [fws for fws in groups.values() if len(fws) >= 2]
    if not shared:
        return "not_comparable", [], []
    diff: set[str] = set()
    names: set[str] = set()
    for fws in shared:
        found = {n for n in LEGACY_FIELDS[key]
                 if len({json.dumps(_field(recs[f], n), sort_keys=True) for f in fws}) > 1}
        found |= st.compare_state(key, recs, fws)
        if found:
            diff |= found
            names.update(fws)
    return ("differing" if diff else "identical"), sorted(diff), sorted(names)


def _measure(key: str, units: dict[tuple, dict[str, dict]]) -> dict:
    tally = {"identical": 0, "not_comparable": 0}
    differing: list[dict] = []
    exercised = 0
    for (case, _repeat), recs in sorted(units.items()):
        if not any(applies(key, r) for r in recs.values()):
            continue
        exercised += 1
        outcome, diff, names = _compare(key, recs)
        if outcome == "differing":
            differing.append({"case": case, "fields": diff, "frameworks": names})
        else:
            tally[outcome] += 1
    compared = tally["identical"] + len(differing)
    return {"exercised": exercised, "cases_compared": compared, "differing": differing, **tally}


def _status(key: str, exercised: int, frameworks: int, why: str | None) -> str:
    if why:
        return "not_readable"
    if key in NOT_EXERCISED or exercised == 0:
        return "not_exercised"
    return "not_run" if frameworks < 2 else "measured"


def build_inventory(runs: dict[str, dict]) -> dict:
    units = _units(runs)
    records = [r for run in runs.values() for r in run.get("cases", [])]
    sources = {r.get("source") for r in runs.values()}
    source = sources.pop() if len(sources) == 1 else "mixed"
    capabilities = []
    for cap in CAPABILITIES:
        m = _measure(cap.key, units)
        why = st.unreadable_reason(records, cap.key)
        status = _status(cap.key, m["exercised"], len(runs), why)
        if status not in ("measured", "not_readable"):
            m.update(cases_compared=0, identical=0, not_comparable=0, differing=[])
        fields = st.state_fields(records, cap.key) or LEGACY_FIELDS[cap.key]
        classes = st.observed_classes(records, cap.key)
        capabilities.append({
            "key": cap.key, "name": cap.name, "plane": cap.plane,
            "held_by": " / ".join(classes) or "not observed (no harness_state in these runs)",
            "artifact": ("read back through the capability contract: " + ", ".join(fields)
                         if classes else "no read-back in these runs"),
            "fields": fields, "readable": why is None, "snapshot_example": st.example(records, cap.key),
            **({"why": why} if why else {}), "status": status,
            "cases_compared": m["cases_compared"], "identical": m["identical"],
            "not_comparable": m["not_comparable"], "differing": m["differing"]})
    return {"generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "source": source if runs else "mixed", "frameworks": sorted(runs),
            "items": ITEMS, "capabilities": capabilities,
            "decision_tokens_differ": token_differences(units)}
