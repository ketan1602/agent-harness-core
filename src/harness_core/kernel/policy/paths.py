"""Deny checks on resolved paths (see resolve.py). Symlinks, globs and `..` are resolved first."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from pathlib import Path, PurePosixPath
from typing import Any

from harness_core.kernel.policy.resolve import candidates, resolve_paths

__all__ = ["candidates", "violation"]


def _denied(rel: Path, patterns: Iterable[str]) -> bool:
    # case-insensitive: macOS and Windows filesystems fold case
    parts = [p.lower() for p in rel.parts]
    return any(
        PurePosixPath(*parts[:i]).match(pat.lower())
        for i in range(1, len(parts) + 1)
        for pat in patterns
    )


def violation(root: Path, arguments: Mapping[str, Any], deny_patterns: Iterable[str]) -> str | None:
    patterns = tuple(deny_patterns)
    for entry in resolve_paths(root, arguments):
        if entry["invalid"]:
            return "invalid path"
        if entry["escapes"]:
            return "path escapes the workspace"
        resolved = Path(entry["path"])
        if resolved != root and _denied(resolved.relative_to(root), patterns):
            return "path is denied"
    return None
