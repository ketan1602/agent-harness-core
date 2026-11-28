"""Baseline compare for the eval gate: store a summary as JSON, fail on regression beyond a
threshold.

A baseline is only meaningful on real tasks; none is recorded in this repo."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from harness_core.kernel.evals import gate_config as g
from harness_core.kernel.evals.result import CaseResult, summarize


@dataclass(frozen=True)
class Thresholds:
    max_pass_drop: float = g.MAX_PASS_DROP
    min_pass_rate: float = g.MIN_PASS_RATE
    max_cost_growth: float = g.MAX_COST_GROWTH
    max_steps_growth: float = g.MAX_STEPS_GROWTH


def snapshot(
    results: list[CaseResult], provisional: bool = False, today: str | None = None
) -> dict:
    """Known-bad cases are listed but excluded from the rates: their failure is not a signal."""
    n = len(results) or 1
    graded = [r for r in results if not r.evidence.get("known_bad")]
    ids = "\n".join(sorted(r.case_id for r in results))
    return {
        "version": 2,
        "provisional": provisional,
        "date": today or date.today().isoformat(),
        "case_set_hash": hashlib.sha256(ids.encode()).hexdigest(),
        "pass_rate": summarize(graded)["pass_rate"],
        "mean_cost": sum(r.cost for r in results) / n,
        "mean_steps": sum(r.evidence.get("steps", 0) for r in results) / n,
        "cases": {r.case_id: r.outcome for r in results},
        "known_bad": sorted(r.case_id for r in results if r.evidence.get("known_bad")),
    }


def save(path: Path | str, snap: dict) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(snap, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def load(path: Path | str) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def results_from_dicts(rows: list[dict]) -> list[CaseResult]:
    return [CaseResult(**row) for row in rows]


def _grew(name: str, base: float, cur: float, limit: float) -> list[str]:
    if cur > base * (1 + limit):
        return [f"{name} grew from {base:.4f} to {cur:.4f} (limit +{limit:.0%})"]
    return []


def _cases(base: dict, cur: dict) -> list[str]:
    out = [
        f"case '{c}' regressed: {o} -> {cur[c]}"
        for c, o in base.items()
        if o == "pass" and c in cur and cur[c] != "pass"
    ]
    out += [
        f"case '{c}' is missing from the current run (case set changed)"
        for c in base
        if c not in cur
    ]
    return out + [
        f"case '{c}' is not in the baseline (case set changed; refresh the baseline deliberately)"
        for c in cur
        if c not in base
    ]


def eval_rot(current: dict) -> list[str]:
    """A known-bad case that passes means the case or its grader no longer detects the defect."""
    return [
        f"known-bad case '{c}' passes: eval rot (the case or grader no longer detects its defect)"
        for c in current.get("known_bad", [])
        if current["cases"].get(c) == "pass"
    ]


def compare(baseline: dict, current: dict, t: Thresholds) -> list[str]:
    """Regression messages; empty means the gate passes."""
    out = []
    if baseline["pass_rate"] - current["pass_rate"] > t.max_pass_drop:
        out.append(
            f"pass rate fell from {baseline['pass_rate']:.3f} to {current['pass_rate']:.3f} "
            f"(limit -{t.max_pass_drop})"
        )
    if current["pass_rate"] < t.min_pass_rate:
        out.append(f"pass rate {current['pass_rate']:.3f} is below minimum {t.min_pass_rate}")
    out += _grew("mean cost", baseline["mean_cost"], current["mean_cost"], t.max_cost_growth)
    out += _grew("mean steps", baseline["mean_steps"], current["mean_steps"], t.max_steps_growth)
    return out + _cases(baseline["cases"], current["cases"]) + eval_rot(current)
