"""Load pilot cases from the seed spec shipped as package data (seed/coding_pilot.yaml).
The spec carries more than the core case format, so it is read here, not by the eval case loader."""

from __future__ import annotations

import shlex
from dataclasses import dataclass
from pathlib import Path

import yaml

from harness_core.kernel.evals.case import Case
from harness_core.kernel.loop import Limits

SEED_PATH = Path(__file__).resolve().parent / "seed" / "coding_pilot.yaml"
_STATE_KEYS = ("verify_exit", "changed_files", "unchanged")


@dataclass(frozen=True)
class PilotCase:
    case: Case
    fixture: str
    verify_argv: tuple[str, ...]
    limits: Limits


def _pilot_case(doc: dict) -> PilotCase:
    state = doc.get("expect_state") or {}
    expect = {k: state[k] for k in _STATE_KEYS if k in state}
    limits = Limits(
        max_steps=int(doc.get("max_steps", 20)), max_cost=float(doc.get("cost_usd_cap", 0.50))
    )
    return PilotCase(
        Case(doc["id"], doc["prompt"], expect),
        doc["fixture"],
        tuple(shlex.split(doc["verify"])),
        limits,
    )


def load_pilot_cases(seed_file: Path | None = None) -> dict[str, PilotCase]:
    """Cases with a fixture, a verify command and an expected verify_exit. Others (platform-tool
    and approval cases) need a tool rig and graders this runner does not have, and are skipped.
    The default seed is the file shipped with the package."""
    docs = yaml.safe_load((seed_file or SEED_PATH).read_text())["cases"]
    return {
        d["id"]: _pilot_case(d)
        for d in docs
        if d.get("fixture") and d.get("verify") and "verify_exit" in (d.get("expect_state") or {})
    }
