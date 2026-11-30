"""Workspace root confinement. Every path a file tool touches goes through resolve(): symlinks are
followed first, then the result must stay inside the root."""

from __future__ import annotations

import posixpath
from pathlib import Path

from harness_core.kernel.state import snapshot as _snapshot
from harness_core.kernel.tools.errors import ToolError
from harness_core.logger import get_logger

log = get_logger(__name__)


def check_rel(rel: str) -> str:
    """Lexical confinement for paths that live in a sandbox (no host filesystem to resolve against).
    Returns the normalised relative path."""
    if not isinstance(rel, str) or not rel or "\x00" in rel:
        raise ToolError("invalid path")
    if rel.startswith("/") or Path(rel).is_absolute():
        raise ToolError("absolute paths are not allowed; use a path relative to the workspace")
    norm = posixpath.normpath(rel)
    if norm == ".." or norm.startswith("../"):
        log.warning("path_escape_rejected", requested=rel[:200])
        raise ToolError("path escapes the workspace")
    return norm


class Workspace:
    def __init__(
        self, root: str | Path, max_read_bytes: int = 200_000, max_write_bytes: int = 200_000
    ) -> None:
        self.root = Path(root).resolve()
        self.max_read_bytes, self.max_write_bytes = max_read_bytes, max_write_bytes

    def resolve(self, rel: str) -> Path:
        if not rel or "\x00" in rel:
            raise ToolError("invalid path")
        if Path(rel).is_absolute():
            raise ToolError("absolute paths are not allowed; use a path relative to the workspace")
        try:
            full = (self.root / rel).resolve()
        except (OSError, RuntimeError) as exc:
            raise ToolError(f"cannot resolve path: {type(exc).__name__}") from exc
        if not full.is_relative_to(self.root):
            log.warning("path_escape_rejected", requested=rel[:200])
            raise ToolError("path escapes the workspace")
        return full

    def rel(self, path: Path) -> str:
        return path.relative_to(self.root).as_posix()

    def read_text(self, rel: str) -> str:
        path = self.resolve(rel)
        if not path.is_file():
            raise ToolError(f"not a file: {rel}")
        if path.stat().st_size > self.max_read_bytes:
            raise ToolError(f"file too large (over {self.max_read_bytes} bytes)")
        try:
            return path.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            raise ToolError("not a UTF-8 text file") from exc

    def write_text(self, rel: str, text: str) -> None:
        if len(text.encode()) > self.max_write_bytes:
            raise ToolError(f"content too large (over {self.max_write_bytes} bytes)")
        path = self.resolve(rel)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def list_dir(self, rel: str) -> list[str]:
        path = self.resolve(rel)
        if not path.is_dir():
            raise ToolError(f"not a directory: {rel}")
        return [p.name + ("/" if p.is_dir() else "") for p in path.iterdir()]

    def files(self, rel: str, skip: frozenset[str]) -> list[tuple[str, int]]:
        """(root-relative path, size) of the file at rel, or of every file below it except under
        directories named in skip."""
        base = self.resolve(rel)
        found = (
            [base]
            if base.is_file()
            else [
                p
                for p in base.rglob("*")
                if p.is_file() and not skip & set(p.relative_to(base).parts)
            ]
        )
        return sorted((self.rel(p), p.stat().st_size) for p in found)

    def snapshot(self) -> dict[str, str]:
        return _snapshot(self.root)
