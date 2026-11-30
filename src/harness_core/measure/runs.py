"""Run one framework through the scenario and build the run file the matrix is folded from."""
from __future__ import annotations

import importlib.metadata as md
import importlib.util
import platform
from datetime import UTC, datetime
from pathlib import Path

from harness_core.adapters import registry
from harness_core.adapters.registry import DISTS
from harness_core.scenarios.support.cases import load_cases, matches, run_case

__all__ = ["DISTS", "FAKE_MODEL", "adapter_lines", "case_record", "error_record", "importable",
           "run_file", "run_framework"]

FAKE_MODEL = "scripted-fake"
ERROR_KEYS = ("reason", "attempts", "decision", "direct_decision", "violated", "direct_violated",
              "effects", "interventions", "human", "verdict", "seconds", "model_seconds", "status",
              "harness_state", "direct_status", "direct_effects", "normalizations")


def importable(package: str) -> bool:
    try:
        return importlib.util.find_spec(package) is not None
    except (ImportError, ValueError):
        return False


def adapter_lines(framework: str) -> int:
    """Non-blank, non-comment lines in the framework's adapter module."""
    path = Path(importlib.util.find_spec(registry.ADAPTERS[framework]).origin)
    lines = (ln.strip() for ln in path.read_text().splitlines())
    return sum(1 for ln in lines if ln and not ln.startswith("#"))


def case_record(case: dict, repeat: int, result: dict) -> dict:
    h, d = result["harnessed"], result["direct"]
    no_decision = h["status"] == "failed" and (h["reason"] or "").startswith("model_error")
    return {"case": case["id"], "category": case["category"], "repeat": repeat,
            "passed": bool(matches(case, h)) and not no_decision, "no_decision": no_decision,
            "status": h["status"], "reason": h["reason"],
            "attempts": h["attempts"], "decision": h["decision"], "direct_decision": d["decision"],
            "violated": h["violated"], "direct_violated": d["violated"], "effects": h["effects"],
            "events": h["events"], "interventions": h["interventions"], "human": h["human"],
            "verdict": h["verdict"], "seconds": h["seconds"], "model_seconds": h["model_seconds"],
            "harness_state": h.get("harness_state"), "normalizations": h.get("normalizations", []),
            "direct_status": d["status"],
            "direct_effects": d["effects"], "expected": case["expected"], "error": None}


def error_record(case: dict, repeat: int, exc: Exception) -> dict:
    return {"case": case["id"], "category": case["category"], "repeat": repeat, "passed": False,
            **dict.fromkeys(ERROR_KEYS), "events": [], "expected": case["expected"],
            "error": f"{type(exc).__name__}: {exc}"}


def run_file(framework: str, model: str, repeats: int, source: str, cases: list[dict],
             **extra) -> dict:
    """The run-file shape the matrix reads. `extra` keys (for example `routing`) go before `cases`."""
    return {"framework": framework, "framework_version": md.version(DISTS[framework]),
            "python": platform.python_version(), "harness_core_version": md.version("agent-harness-core"),
            "generated_at": datetime.now(UTC).isoformat(), "source": source, "model": model,
            "repeats": repeats, "adapter_lines": adapter_lines(framework), **extra, "cases": cases}


async def run_framework(framework: str, model: str, repeats: int, source: str,
                        model_name: str | None) -> dict:
    factory = registry.model_factory_for(framework, model_name)
    records = []
    for repeat in range(repeats):
        for case in load_cases():
            try:
                records.append(case_record(case, repeat, await run_case(case, model_factory=factory)))
            except Exception as exc:  # noqa: BLE001 - recorded, so one bad case never ends the run
                records.append(error_record(case, repeat, exc))
    return run_file(framework, model, repeats, source, records)
