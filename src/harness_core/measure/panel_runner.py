"""The `panel` command: run the matrix once per model, each in its own directory, and build the panel."""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

from harness_core.measure import store
from harness_core.measure._emit import Emit, silent
from harness_core.measure.panel import build_panel, slugify

DESCRIPTION = """Run the matrix once per model (each in its own measurements directory) and build the panel.

Usage: panel --model ID [--model ID ...] [--repeats N] [--fake-endpoint]
             [--strands-python PATH] [--summary-only]
"""
MAIN_FRAMEWORKS = ["langgraph", "autogen", "google_adk"]
CLI = [sys.executable, "-m", "harness_core.measure.cli"]


def models_dir() -> Path:
    return store.MEASUREMENTS / "models"


def commands(model: str, args: argparse.Namespace, emit: Emit = silent) -> list[tuple[str, list[str]]]:
    base = ["matrix", "--repeats", str(args.repeats), "--model", model]
    fake = ["--fake-endpoint"] if args.fake_endpoint else []
    steps = [("main frameworks", [*CLI, *base, "--framework", *MAIN_FRAMEWORKS, *fake])]
    if Path(args.strands_python).exists():
        steps.append(("strands", [args.strands_python, *CLI[1:], *base, "--framework", "strands", *fake]))
    else:
        emit(f"skip strands: {args.strands_python} not found")
    steps += [("merge", [*CLI, "matrix", "--merge-only"]), ("inventory", [*CLI, "inventory"])]
    return steps


def run_model(model: str, args: argparse.Namespace, emit: Emit = silent) -> list[str]:
    env = {**os.environ, store.ENV_VAR: str(models_dir() / slugify(model))}
    failures = []
    for label, cmd in commands(model, args, emit):
        if subprocess.run(cmd, check=False, env=env).returncode != 0:
            failures.append(f"{model}: {label}")
    return failures


def load_models() -> dict[str, dict]:
    models = {}
    root = models_dir()
    for d in sorted(p for p in root.glob("*") if p.is_dir()) if root.is_dir() else []:
        matrix = d / store.MATRIX
        if matrix.exists():
            runs = {p.stem: json.loads(p.read_text()) for p in sorted((d / "matrix_runs").glob("*.json"))}
            models[d.name] = {"matrix": json.loads(matrix.read_text()), "runs": runs}
    return models


def add_arguments(ap: argparse.ArgumentParser) -> None:
    ap.add_argument("--model", action="append", default=[])
    ap.add_argument("--repeats", type=int, default=5)
    ap.add_argument("--fake-endpoint", action="store_true")
    ap.add_argument("--strands-python", default=str(Path.cwd() / ".venvs/strands/bin/python"))
    ap.add_argument("--summary-only", action="store_true")


def run(args: argparse.Namespace, emit: Emit = silent) -> int:
    failures = []
    if not args.summary_only:
        for model in args.model:
            failures += run_model(model, args, emit)
    emit(f"panel -> {store.write('panel.json', build_panel(load_models()))}")
    for f in failures:
        emit(f"FAILED {f}", "err")
    return 1 if failures else 0
