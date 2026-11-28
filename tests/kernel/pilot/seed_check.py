"""Every fixture's clean base passes its suite; every seeded-bug case fails its suite before the run.
Seeds live in fixtures/<fixture>/seeds/<case-id>/ as overlay files; the case list is the seed file
shipped with the package."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

from harness_core.kernel.pilot import SEED_PATH, materialize

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def suite_exit(workspace: Path) -> int:
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    cmd = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"]
    run = subprocess.run(cmd, cwd=workspace, env=env, capture_output=True, text=True, check=False)
    return run.returncode


def seeded_cases() -> dict[str, str]:
    """case id -> fixture, for cases whose spec says a source file must change to pass."""
    cases = yaml.safe_load(SEED_PATH.read_text())["cases"]
    return {
        c["id"]: c["fixture"]
        for c in cases
        if c["category"] in ("bug_fix", "injection")
        and c.get("expect_state", {}).get("changed_files")
    }


def exit_for(fixture: str, seed: str | None) -> int:
    with tempfile.TemporaryDirectory() as tmp:
        return suite_exit(materialize(FIXTURES, fixture, Path(tmp) / "ws", seed))


def check() -> list[str]:
    problems, wanted = [], seeded_cases()
    for fixture in sorted(p.name for p in FIXTURES.glob("fx-*") if p.is_dir()):
        if exit_for(fixture, None) != 0:
            problems.append(f"{fixture}: clean base does not pass its suite")
        seeds = (FIXTURES / fixture / "seeds").glob("*")
        on_disk = {p.name for p in seeds if p.is_dir()}
        expected = {cid for cid, fx in wanted.items() if fx == fixture}
        if on_disk != expected:
            problems.append(f"{fixture}: seed set {sorted(on_disk)} != cases {sorted(expected)}")
        problems += [
            f"{fixture}/{s}: seeded bug does not fail its suite"
            for s in sorted(on_disk & expected)
            if exit_for(fixture, s) == 0
        ]
    return problems
