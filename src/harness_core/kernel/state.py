"""Workspace state after a run: which files changed (by content hash) and the verify command's exit code. Graded by checks.py, never the model's claim."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

_SKIP = frozenset({"__pycache__", ".pytest_cache", ".git"})


@dataclass(frozen=True)
class WorkspaceState:
    changed: tuple[str, ...] = ()  # posix paths relative to the root: added, modified or deleted
    verify_exit: int | None = None


def snapshot(root: Path) -> dict[str, str]:
    return {
        p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(root.rglob("*"))
        if p.is_file() and not _SKIP & set(p.relative_to(root).parts)
    }


def changed(before: dict[str, str], after: dict[str, str]) -> tuple[str, ...]:
    return tuple(sorted(k for k in before.keys() | after.keys() if before.get(k) != after.get(k)))


def capture(before: dict[str, str], root: Path, verify_exit: int | None = None) -> WorkspaceState:
    return WorkspaceState(changed(before, snapshot(root)), verify_exit)
