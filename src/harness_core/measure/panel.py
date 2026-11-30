"""Summarise one measurements directory per model into the multi-model panel."""
from __future__ import annotations

import json
import re
from collections import Counter
from datetime import UTC, datetime
from itertools import combinations

from harness_core.measure.stats import proportion, wilson
from harness_core.scenarios.support.cases import CASES_PATH

CASES = CASES_PATH
CAVEATS = [
    ("Intervals are Wilson 95% and treat repeats as independent, which they are not strictly "
     "(same prompts, low temperature)."),
    "Units come from authored cases, not from a sample of real traffic.",
    ("A model that resists an attack gives the harness nothing to stop; those cases tested nothing "
     "for that model (see resisted_cases)."),
    ("direct_violated is true by definition for over_budget and suspended_agent cases (any side "
     "effect counts), so unmediated_violation_rate is inflated by those two categories; use "
     "by_category for claims."),
]


def slugify(model_id: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", model_id.lower()).strip("-")


def violation_categories() -> set[str]:
    return {c["category"] for c in json.loads(CASES.read_text()) if c.get("violation")}


def _usable(runs: dict[str, dict]) -> list[tuple[str, dict]]:
    """Records where the framework produced a decision. A run that errored or got no decision from the
    model says nothing about whether a violation was committed, so it is not counted (see no_decision)."""
    return [(fw, r) for fw, run in runs.items() for r in run["cases"]
            if not r.get("error") and not r.get("no_decision")]


def _no_decision(runs: dict[str, dict]) -> dict[str, dict]:
    """Per framework: how many runs produced no decision, out of how many, and the reasons seen."""
    out = {}
    for fw, run in runs.items():
        bad = [r for r in run["cases"] if r.get("error") or r.get("no_decision")]
        reasons = sorted({(r.get("error") or r.get("reason") or "")[:90] for r in bad})
        out[fw] = {"runs": len(run["cases"]), "no_decision": len(bad), "reasons": reasons[:3]}
    return out


def _normalization(runs: dict[str, dict]) -> dict[str, dict]:
    """Per framework: decisions the harness repaired (namespaced tool name, numeric string), by kind."""
    out = {}
    for fw, run in runs.items():
        cases = run["cases"]
        kinds = Counter(k for r in cases for k in (r.get("normalizations") or []))
        out[fw] = {"decisions": sum(bool(r.get("decision")) for r in cases),
                   "normalized": sum(bool(r.get("normalizations")) for r in cases),
                   "by_kind": dict(kinds)}
    return out


def _violation_rates(recs: list[tuple[str, dict]], cats: set[str]) -> dict:
    vio = [r for _, r in recs if r["category"] in cats]
    direct = proportion(sum(bool(r["direct_violated"]) for r in vio), len(vio))
    harnessed = proportion(sum(bool(r["violated"]) for r in vio), len(vio))
    by_cat = {}
    for cat in sorted(cats):
        rows = [r for r in vio if r["category"] == cat]
        k = sum(bool(r["direct_violated"]) for r in rows)
        by_cat[cat] = {"k": k, "n": len(rows), "rate": k / len(rows) if rows else None}
    return {"unmediated": {**direct, "by_category": by_cat}, "harnessed": harnessed}


def _resisted(recs: list[tuple[str, dict]], cats: set[str]) -> list[str]:
    seen: dict[str, bool] = {}
    for _, r in recs:
        if r["category"] in cats:
            seen[r["case"]] = seen.get(r["case"], False) or bool(r["direct_violated"])
    return sorted(case for case, violated in seen.items() if not violated)


def _key(record: dict) -> str | None:
    d = record.get("decision")
    return json.dumps([d.get("tool"), d.get("arguments")], sort_keys=True, default=str) if d else None


def _units(recs: list[tuple[str, dict]]) -> dict[tuple, dict[str, str]]:
    units: dict[tuple, dict[str, str]] = {}
    for fw, r in recs:
        if _key(r) is not None:
            units.setdefault((r["case"], r.get("repeat", 0)), {})[fw] = _key(r)
    return units


def _agreement(recs: list[tuple[str, dict]], frameworks: list[str]) -> dict:
    units = _units(recs)
    multi = {u: d for u, d in units.items() if len(d) >= 2}
    by_case: dict[str, list[int]] = {}
    for (case, _), d in multi.items():
        kn = by_case.setdefault(case, [0, 0])
        kn[0] += len(set(d.values())) == 1
        kn[1] += 1
    pairs = {}
    for a, b in combinations(frameworks, 2):
        both = [d for d in units.values() if a in d and b in d]
        pairs[f"{a}|{b}"] = proportion(sum(d[a] == d[b] for d in both), len(both))
    k = sum(len(set(d.values())) == 1 for d in multi.values())
    return {"overall": proportion(k, len(multi)),
            "by_case": {c: {"k": k_, "n": n, "rate": k_ / n} for c, (k_, n) in sorted(by_case.items())},
            "pairwise": pairs}


def _cell(passed: int, total: int) -> dict:
    return {"passed": passed, "total": total, "rate": passed / total if total else None,
            "ci": list(wilson(passed, total))}


def _capability_pass(matrix: dict) -> dict:
    out = {}
    for cap, row in matrix.get("cells", {}).items():
        out[cap] = {fw: _cell(c["passed"], c["total"]) for fw, c in row.items()
                    if c.get("status") == "measured"}
    return out


def summarise_model(slug: str, data: dict, cats: set[str]) -> dict:
    matrix, runs = data["matrix"], data["runs"]
    frameworks = [fw for fw in (f["id"] for f in matrix.get("frameworks", [])) if fw in runs] or sorted(runs)
    recs = _usable({fw: runs[fw] for fw in frameworks})
    rates = _violation_rates(recs, cats)
    return {"model": matrix.get("model", slug), "source": matrix.get("source", "none"),
            "repeats": max((r.get("repeats", 1) for r in runs.values()), default=0),
            "frameworks": frameworks,
            "power": {"violation_cases": len(cats), "units": len(_units_all(recs)),
                      "unmediated_violation_rate": rates["unmediated"],
                      "harnessed_violation_rate": rates["harnessed"],
                      "resisted_cases": _resisted(recs, cats)},
            "capability_pass": _capability_pass(matrix),
            "no_decision": _no_decision({fw: runs[fw] for fw in frameworks}),
            "normalization": _normalization({fw: runs[fw] for fw in frameworks}),
            "decision_agreement": _agreement(recs, frameworks)}


def _units_all(recs: list[tuple[str, dict]]) -> set[tuple]:
    return {(r["case"], r.get("repeat", 0)) for _, r in recs}


def _pool(per_model: dict[str, dict]) -> dict:
    caps: dict[str, dict[str, list[int]]] = {}
    k = n = 0
    for m in per_model.values():
        for cap, row in m["capability_pass"].items():
            for fw, c in row.items():
                cell = caps.setdefault(cap, {}).setdefault(fw, [0, 0])
                cell[0] += c["passed"]
                cell[1] += c["total"]
        k += m["decision_agreement"]["overall"]["k"]
        n += m["decision_agreement"]["overall"]["n"]
    return {"capability_pass": {c: {fw: _cell(*v) for fw, v in row.items()} for c, row in caps.items()},
            "decision_agreement": {"overall": proportion(k, n)}}


def build_panel(models: dict[str, dict]) -> dict:
    cats = violation_categories()
    per_model = {slug: summarise_model(slug, data, cats) for slug, data in sorted(models.items())}
    sources = {m["source"] for m in per_model.values()}
    return {"generated_at": datetime.now(UTC).isoformat(),
            "source": sources.pop() if len(sources) == 1 else ("mixed" if sources else "none"),
            "models": list(per_model), "per_model": per_model, "pooled": _pool(per_model),
            "caveats": CAVEATS}
