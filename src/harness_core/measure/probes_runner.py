"""The `probes` command: native probes (telemetry, runaway, tools) per framework importable here.

Each probe runs in a fresh subprocess (OpenTelemetry's provider is process-global) against a local
scripted endpoint. No live model is called and no .env is read.
"""
from __future__ import annotations

import argparse
import asyncio
import importlib
import importlib.metadata as md
import json
import platform
import subprocess
import sys
from datetime import UTC, datetime

from harness_core.adapters import registry
from harness_core.measure import native
from harness_core.measure._emit import Emit, silent
from harness_core.measure.runs import DISTS, importable

DESCRIPTION = """Run the native probes (telemetry, runaway, tools) for each framework importable here.

Usage: probes [--framework NAME ...]
Strands lives in its own venv, so run with that interpreter for it. Writes
measurements/native_probes/<framework>.json.
"""
PROBES = ("telemetry", "runaway", "tools")
SENTINEL = "PROBE_RESULT "
TIMEOUT_S = 300


def worker(framework: str, probe: str, emit: Emit = silent) -> int:
    """Run one probe in this process and emit its result as one sentinel-prefixed json line."""
    result = asyncio.run(importlib.import_module(f"harness_core.probes.{probe}").run(framework))
    emit(SENTINEL + json.dumps(result))
    return 0


def failed(error: str) -> dict:
    side = {"score": None, "evidence": {"error": error}}
    return {"native": side, "harnessed": side}


def run_in_subprocess(framework: str, probe: str) -> dict:
    cmd = [sys.executable, "-m", "harness_core.measure.cli", "probes", "--worker", framework, probe]
    try:
        done = subprocess.run(cmd, capture_output=True, text=True, timeout=TIMEOUT_S, check=False)
    except subprocess.TimeoutExpired:
        return failed(f"probe timed out after {TIMEOUT_S}s")
    lines = [ln for ln in done.stdout.splitlines() if ln.startswith(SENTINEL)]
    if done.returncode != 0 or not lines:
        return failed(f"worker exit {done.returncode}: {done.stderr.strip()[-300:]}")
    return json.loads(lines[-1][len(SENTINEL):])


def run_framework(framework: str) -> dict:
    return {"framework": framework, "framework_version": md.version(DISTS[framework]),
            "python": platform.python_version(),
            "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "probes": {p: run_in_subprocess(framework, p) for p in PROBES}, "note": native.NOTE}


def add_arguments(ap: argparse.ArgumentParser) -> None:
    ap.add_argument("--framework", nargs="+", choices=sorted(registry.ADAPTERS))
    ap.add_argument("--worker", nargs=2, metavar=("FRAMEWORK", "PROBE"), help=argparse.SUPPRESS)


def run(args: argparse.Namespace, emit: Emit = silent) -> int:
    if args.worker:
        return worker(*args.worker, emit=emit)
    for fw in args.framework or list(registry.ADAPTERS):
        if not importable(registry.PACKAGES[fw]):
            emit(f"skip {fw}: package {registry.PACKAGES[fw]!r} not importable here")
            continue
        record = run_framework(fw)
        path = native.write_probe(fw, record)
        scores = {p: (r["native"]["score"], r["harnessed"]["score"]) for p, r in record["probes"].items()}
        emit(f"{fw}: {scores} -> {path}")
    return 0
