"""Where measurements live and how they are read and written. Every number an experiment reports
is produced by a run and stored here, never typed into a page or a document."""
from __future__ import annotations

import json
import os
from pathlib import Path

ENV_VAR = "HARNESS_MEASUREMENTS_DIR"
DEFAULT_DIR = Path.cwd() / "measurements"
# HARNESS_MEASUREMENTS_DIR (absolute, or relative to the current working directory) redirects
# every read and write.
MEASUREMENTS = Path.cwd() / os.environ[ENV_VAR] if os.environ.get(ENV_VAR) else DEFAULT_DIR
RUNS = MEASUREMENTS / "matrix_runs"
MATRIX, INVENTORY, POI = "conformance_matrix.json", "embedded_state.json", "poi_comparison.json"


def read(name: str) -> dict | None:
    path = MEASUREMENTS / name
    return json.loads(path.read_text()) if path.exists() else None


def write(name: str, data: dict) -> Path:
    path = MEASUREMENTS / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=False) + "\n")
    return path


def run_path(framework: str) -> Path:
    return RUNS / f"{framework}.json"


def load_runs() -> dict[str, dict]:
    """Per-framework run records written by `cli matrix`, keyed by framework."""
    return {p.stem: json.loads(p.read_text()) for p in sorted(RUNS.glob("*.json"))} if RUNS.is_dir() else {}
