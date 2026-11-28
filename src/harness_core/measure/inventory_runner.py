"""The `inventory` command: read the matrix run files and write embedded_state.json."""
from __future__ import annotations

import argparse

from harness_core.measure import store
from harness_core.measure._emit import Emit, silent
from harness_core.measure.inventory import build_inventory

DESCRIPTION = "Read the matrix run files and write measurements/embedded_state.json."


def add_arguments(ap: argparse.ArgumentParser) -> None:
    """The inventory command takes no flags."""


def run(args: argparse.Namespace, emit: Emit = silent) -> int:
    runs = store.load_runs()
    if not runs:
        emit("no run files in measurements/matrix_runs; run the matrix first")
        return 1
    data = build_inventory(runs)
    path = store.write(store.INVENTORY, data)
    for c in data["capabilities"]:
        emit(f"{c['key']:<14} {c['status']:<13} compared={c['cases_compared']} "
             f"identical={c['identical']} differing={len(c['differing'])} "
             f"not_comparable={c['not_comparable']} held_by={c['held_by']}"
             + ("" if c["readable"] else f" NOT READABLE: {c['why']}"))
    emit(f"wrote {path}")
    return 0
