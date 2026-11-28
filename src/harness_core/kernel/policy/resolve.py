"""Pure-Python path resolution shared by decide() and the OPA adapter.

Python resolves symlinks, `..` and globs against the real filesystem; Rego enforces rules on the
result.
"""

from __future__ import annotations

import glob
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any

_PATH_KEYS = (
    "path",
    "paths",
    "file",
    "filename",
    "dir",
    "directory",
    "cwd",
    "target",
    "source",
    "dest",
)
_GLOB = frozenset("*?[")


def candidates(arguments: Mapping[str, Any]) -> list[str]:
    out: list[str] = []
    for key in (*_PATH_KEYS, "argv"):
        value = arguments.get(key)
        out += [v for v in (value if isinstance(value, list) else [value]) if isinstance(v, str)]
    return out


def _tails(arg: str) -> Iterator[str]:
    if "=" in arg:
        yield arg.split("=", 1)[1]
    if not arg.startswith("-"):
        yield arg


def _expand(root: Path, tail: str) -> Iterator[Path]:
    yield (root / tail).resolve()
    if _GLOB & set(tail):
        for hit in glob.glob(tail, root_dir=root, recursive=True, include_hidden=True):
            yield (root / hit).resolve()


def resolve_paths(root: Path, arguments: Mapping[str, Any]) -> list[dict[str, Any]]:
    """One entry per resolved candidate: {tail, path, escapes, invalid}. `root` must be resolved."""
    out: list[dict[str, Any]] = []
    for arg in candidates(arguments):
        for tail in _tails(arg):
            if "\x00" in tail:
                out.append({"tail": tail, "path": None, "escapes": True, "invalid": True})
                continue
            out += [
                {
                    "tail": tail,
                    "path": str(p),
                    "escapes": not p.is_relative_to(root),
                    "invalid": False,
                }
                for p in _expand(root, tail)
            ]
    return out
