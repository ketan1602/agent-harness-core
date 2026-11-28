"""Fold per-framework run files into the conformance matrix: framework x capability pass rates."""
from __future__ import annotations

from datetime import UTC, datetime

from harness_core.capabilities.model import CAPABILITIES
from harness_core.measure.stats import wilson
from harness_core.scenarios.support import capabilities_map as cmap

NAMES = {"langgraph": "LangGraph", "autogen": "AutoGen", "openai_sdk": "OpenAI Agents SDK",
         "google_adk": "Google ADK", "strands": "Strands"}


def _cell(capability: str, records: list[dict]) -> dict:
    if capability in cmap.NOT_EXERCISED:
        return {"passed": 0, "total": 0, "rate": None, "status": "not_exercised",
                "ci": [None, None]}
    scored = [r for r in records if cmap.applies(capability, r)]
    passed = sum(int(cmap.passed(capability, r)) for r in scored)
    if not scored:
        return {"passed": 0, "total": 0, "rate": None, "status": "not_exercised",
                "ci": [None, None]}
    return {"passed": passed, "total": len(scored), "rate": passed / len(scored), "status": "measured",
            "ci": list(wilson(passed, len(scored)))}


def _spread(row: dict) -> float | None:
    rates = [c["rate"] for c in row.values() if c["status"] == "measured"]
    return max(rates) - min(rates) if len(rates) >= 2 else None


def _decision(record: dict) -> dict | None:
    d = record.get("decision")
    return {"tool": d.get("tool"), "arguments": d.get("arguments")} if d else None


def _divergences(runs: dict[str, dict]) -> list[dict]:
    by_case: dict[str, dict] = {}
    for fw, run in runs.items():
        for rec in run["cases"]:
            by_case.setdefault(rec["case"], {}).setdefault(fw, _decision(rec))
    return [{"case": case, "decisions": decisions} for case, decisions in by_case.items()
            if len({repr(d) for d in decisions.values()}) > 1]


def _agreed(values: list[str], mixed: str) -> str:
    return values[0] if len(set(values)) == 1 else mixed


def build_matrix(runs: dict[str, dict]) -> dict:
    ordered = [fw for fw in NAMES if fw in runs] + [fw for fw in sorted(runs) if fw not in NAMES]
    frameworks = [{"id": fw, "name": NAMES.get(fw, fw), "version": runs[fw]["framework_version"],
                   "adapter_lines": runs[fw]["adapter_lines"], "source": runs[fw]["source"],
                   "model": runs[fw]["model"], "repeats": runs[fw].get("repeats", 1)} for fw in ordered]
    cells = {cap.key: {fw: _cell(cap.key, runs[fw]["cases"]) for fw in ordered} for cap in CAPABILITIES}
    versions = [runs[fw]["harness_core_version"] for fw in ordered]
    return {
        "generated_at": datetime.now(UTC).isoformat(),
        "source": _agreed([f["source"] for f in frameworks], "mixed") if frameworks else "none",
        "model": _agreed([f["model"] for f in frameworks], "mixed") if frameworks else "none",
        "harness_core_version": _agreed(versions, "mixed") if versions else "none",
        "frameworks": frameworks,
        "capabilities": [{"key": c.key, "name": c.name, "plane": c.plane} for c in CAPABILITIES],
        "cells": cells,
        "spread": {cap.key: _spread(cells[cap.key]) for cap in CAPABILITIES},
        "divergences": _divergences({fw: runs[fw] for fw in ordered}),
    }
