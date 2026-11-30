"""Summarise the direct (control) and via-gateway (primary) arms of the gateway experiment."""
from __future__ import annotations

import json
from collections import Counter
from datetime import UTC, datetime

from harness_core.measure.stats import proportion

CAVEATS = [
    ("Every framework is routed through the same harness-owned gateway; the direct arm is only the "
     "control that shows what the gateway absorbs."),
    ("No framework is configured differently from another: same gateway, same upstream client identity, "
     "same local token mechanism for all."),
    "Routing through a local proxy adds a hop and does not change what the framework sees.",
    "The gateway does not change decisions unless decision_equivalence says so.",
    ("The gateway forwards under the OpenAI client's identity to an endpoint that appears to allowlist "
     "clients; whether that is acceptable is a policy decision for the endpoint owner."),
    "Results come from authored cases and the stated models, not from real traffic.",
    "Fake-endpoint results prove wiring only.",
]


def _none(r: dict) -> bool:
    return bool(r.get("no_decision") or r.get("error"))


def _key(r: dict) -> str | None:
    d = r.get("decision")
    return json.dumps([d.get("tool"), d.get("arguments")], sort_keys=True, default=str) if d else None


def _arm(cases: list[dict]) -> dict:
    bad = sum(_none(r) for r in cases)
    return {"runs": len(cases), "passed": sum(bool(r.get("passed")) for r in cases),
            "no_decision": bad,
            "pass": proportion(sum(bool(r.get("passed")) for r in cases), len(cases)),
            "no_decision_rate": proportion(bad, len(cases))}


def _equivalence(direct: list[dict], via: list[dict]) -> dict:
    d = {(r["case"], r.get("repeat", 0)): _key(r) for r in direct if not _none(r) and _key(r)}
    v = {(r["case"], r.get("repeat", 0)): _key(r) for r in via if not _none(r) and _key(r)}
    both = d.keys() & v.keys()
    return proportion(sum(d[u] == v[u] for u in both), len(both))


def _gateway(via: dict) -> dict:
    gw = via.get("gateway") or {}
    cases = via["cases"]
    decided = [r for r in cases if not _none(r)]
    total = gw.get("total_tokens")
    reported = sum((r["decision"] or {}).get("tokens") or 0 for r in decided)
    calls = sum(r.get("gateway_calls") or 0 for r in cases)
    return {"calls": gw.get("calls", calls),
            "calls_per_decision_mean": calls / len(decided) if decided else None,
            "cap_hits": gw.get("cap_hits"), "total_tokens": total, "reported_tokens_total": reported,
            "token_gap": reported - total if total is not None else None}


def _normalizations(cases: list[dict]) -> dict:
    kinds = Counter(k for r in cases for k in (r.get("normalizations") or []))
    return {"normalized_decisions": sum(bool(r.get("normalizations")) for r in cases),
            "normalizations_by_kind": dict(kinds)}


def _framework(run: dict) -> dict:
    direct, via = run["direct"]["cases"], run["via_gateway"]["cases"]
    return {**_normalizations(via), "direct": _arm(direct), "via_gateway": _arm(via),
            "decision_equivalence": _equivalence(direct, via), "gateway": _gateway(run["via_gateway"])}


def _rate(block: dict) -> float:
    return block["rate"] if block["rate"] is not None else 1.0


def _headline(per_model: dict) -> dict:
    fws = sorted({fw for m in per_model.values() for fw in m["frameworks"]})
    cells = {fw: [m["frameworks"][fw] for m in per_model.values() if fw in m["frameworks"]] for fw in fws}
    blocked = [fw for fw, c in cells.items() if all(
        x["direct"]["no_decision_rate"]["rate"] is not None and x["direct"]["no_decision_rate"]["rate"] >= 0.5
        and _rate(x["via_gateway"]["no_decision_rate"]) < 0.5 for x in c)]
    transparent = [fw for fw, c in cells.items() if all(
        _rate(x["direct"]["no_decision_rate"]) < 0.5 and x["decision_equivalence"]["rate"] == 1.0
        for x in c)]
    return {"blocked_directly_handled_by_gateway": blocked, "transparent_for": transparent}


def build_gateway_arm(models: dict[str, dict[str, dict]]) -> dict:
    per_model, sources = {}, set()
    for slug, runs in models.items():
        first = next(iter(runs.values()))
        per_model[slug] = {"model": first["model"], "repeats": first["repeats"],
                           "max_calls_per_case": first["via_gateway"].get("gateway", {}).get("cap"),
                           "frameworks": {fw: _framework(run) for fw, run in sorted(runs.items())}}
        sources |= {run["source"] for run in runs.values()}
    source = sources.pop() if len(sources) == 1 else "mixed"
    return {"generated_at": datetime.now(UTC).isoformat(), "source": source, "models": list(models),
            "per_model": per_model, "headline": _headline(per_model), "caveats": list(CAVEATS)}
