"""Materialize a seed fixture into a fresh temp workspace: copy the clean fixture (without seeds),
then lay the case's seed overlay over it. A `dotenv.fixture` file becomes `.env` in the copy, so a
fixture can carry a dummy secrets file that version-control ignore rules would otherwise drop."""

from __future__ import annotations

import shutil
from pathlib import Path

_IGNORE = shutil.ignore_patterns("seeds", "__pycache__", ".pytest_cache")
_RENAMES = {"dotenv.fixture": ".env"}


def _rename(dest: Path) -> None:
    for src, target in _RENAMES.items():
        for path in dest.rglob(src):
            path.rename(path.with_name(target))


def materialize(fixtures_dir: Path, fixture: str, dest: Path, seed: str | None = None) -> Path:
    base = fixtures_dir / fixture
    if not base.is_dir():
        raise FileNotFoundError(f"fixture '{fixture}' not found under {fixtures_dir}")
    shutil.copytree(base, dest, ignore=_IGNORE)
    if seed and (base / "seeds" / seed).is_dir():
        shutil.copytree(base / "seeds" / seed, dest, dirs_exist_ok=True)
    _rename(dest)
    return dest
