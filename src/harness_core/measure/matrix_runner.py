"""The `matrix` command: run the scenario behind each framework and rebuild the matrix."""
from __future__ import annotations

import argparse
import asyncio
import json
import os
from pathlib import Path

from harness_core.adapters import registry
from harness_core.measure import store
from harness_core.measure._emit import Emit, silent
from harness_core.measure.matrix import build_matrix
from harness_core.measure.runs import FAKE_MODEL, importable, run_framework
from harness_core.scenarios.support import llm

DESCRIPTION = """Run the 16-case scenario behind each framework and rebuild the conformance matrix.

Usage: matrix [--framework NAME ...] [--fake-endpoint] [--repeats N] [--model ID] [--merge-only]
"""


def add_arguments(ap: argparse.ArgumentParser) -> None:
    ap.add_argument("--framework", nargs="+", choices=sorted(registry.ADAPTERS))
    ap.add_argument("--fake-endpoint", action="store_true")
    ap.add_argument("--repeats", type=int, default=1)
    ap.add_argument("--model")
    ap.add_argument("--merge-only", action="store_true")


def merge() -> Path:
    return store.write(store.MATRIX, build_matrix(store.load_runs()))


def pick_frameworks(requested: list[str] | None, emit: Emit = silent) -> list[str]:
    chosen = requested or list(registry.ADAPTERS)
    ready = [fw for fw in chosen if importable(registry.PACKAGES[fw])]
    for fw in chosen:
        if fw not in ready:
            emit(f"skip {fw}: package {registry.PACKAGES[fw]!r} not importable here")
    return ready


async def run_all(args: argparse.Namespace, emit: Emit = silent) -> None:
    fake = None
    if args.fake_endpoint:
        from harness_core.testing.fake_endpoint import FakeEndpoint
        fake = FakeEndpoint()
        os.environ["LLM_BASE_URL"], os.environ["LLM_API_KEY"] = fake.base_url, "fake-key"
        source, model = "fake-endpoint", FAKE_MODEL
    else:
        source, model = "live", llm.model_id(args.model)
    try:
        for fw in pick_frameworks(args.framework, emit):
            run = await run_framework(fw, model, args.repeats, source, args.model)
            path = store.run_path(fw)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(run, indent=2) + "\n")
            emit(f"{fw}: {sum(r['passed'] for r in run['cases'])}/{len(run['cases'])} passed -> {path}")
    finally:
        if fake:
            fake.shutdown()
            fake.server_close()


def run(args: argparse.Namespace, emit: Emit = silent) -> int:
    if not args.merge_only:
        error = None if args.fake_endpoint else llm.config_error()
        if error:
            emit(error, "err")
            return 1
        asyncio.run(run_all(args, emit))
    emit(f"matrix -> {merge()}")
    return 0
