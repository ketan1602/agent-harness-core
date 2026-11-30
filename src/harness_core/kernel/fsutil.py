"""Atomic file writes and validated store keys, shared by every file-backed store. One JSON file per key, written atomically (temp file + rename) so a crash never leaves a torn record.
Single-writer by design: no cross-process locking. Keys are validated so a run id can never escape the root directory."""

from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path

_SEGMENT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")


def safe_path(root: Path, key: str) -> Path:
    parts = key.split("/")
    if not all(_SEGMENT.match(p) and p != ".." for p in parts):
        raise ValueError(f"invalid store key: {key!r}")
    return root.joinpath(*parts[:-1], parts[-1] + ".json")


def atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "w") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
