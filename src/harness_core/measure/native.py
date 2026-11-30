"""Native-probe results: where they are stored and how they become per-pillar scores. Pure apart
from reading and writing json under measurements/native_probes/."""
from __future__ import annotations

import json
from pathlib import Path

from harness_core.measure import store

NATIVE_PROBES = "native_probes"
NOTE = "deterministic framework properties, single run"
# probe -> POI pillar it measures, and the harness capability its harnessed score relates to
PROBE_PILLAR = {"telemetry": "P3", "runaway": "P2", "tools": "P6"}
PILLAR_CAPABILITY = {"P3": "observability", "P2": "execution", "P6": "tools"}


def probes_dir() -> Path:
    return store.MEASUREMENTS / NATIVE_PROBES


def write_probe(framework: str, record: dict) -> Path:
    path = probes_dir() / f"{framework}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, indent=2) + "\n")
    return path


def load_probes() -> dict[str, dict]:
    """Every per-framework probe file, keyed by framework id."""
    root = probes_dir()
    return {p.stem: json.loads(p.read_text()) for p in sorted(root.glob("*.json"))} if root.is_dir() else {}


def build_scores(probes: dict[str, dict]) -> dict[str, dict]:
    """{pillar: {"native": {fw: score}, "harnessed": {fw: score}}}; a probe that errored has no score."""
    out: dict[str, dict] = {p: {"native": {}, "harnessed": {}} for p in PROBE_PILLAR.values()}
    for framework, record in probes.items():
        for probe, pillar in PROBE_PILLAR.items():
            for side in ("native", "harnessed"):
                score = ((record.get("probes") or {}).get(probe) or {}).get(side, {}).get("score")
                if score is not None:
                    out[pillar][side][framework] = float(score)
    return out
