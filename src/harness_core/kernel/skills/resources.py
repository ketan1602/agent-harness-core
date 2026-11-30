"""Level 3 of progressive disclosure: files under a skill's references/, scripts/ or assets/.
Confined to the skill directory (no traversal, absolute paths or symlinks), size-capped and text
only. Content is returned as text; nothing here executes anything."""

from __future__ import annotations

import os
import re
import stat
from pathlib import Path

from harness_core.kernel.skills.errors import SkillError

RESOURCE_DIRS = ("references", "scripts", "assets")
DEFAULT_MAX_BYTES = 65_536
_SEGMENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
_REFERENCE = re.compile(r"\b(?:references|scripts|assets)/[A-Za-z0-9._/-]+")


def check_rel(path: object) -> tuple[str, str]:
    """A resource path is exactly `<references|scripts|assets>/<file>`: one level deep."""
    parts = path.split("/") if isinstance(path, str) else []
    ok = len(parts) == 2 and parts[0] in RESOURCE_DIRS and _SEGMENT.fullmatch(parts[1])
    if not ok:
        raise SkillError(
            f"resource path {path!r} refused: it must be '<{'|'.join(RESOURCE_DIRS)}>/<file>' "
            "(one level deep, no traversal, no absolute path)"
        )
    return parts[0], parts[1]


def deep_references(body: str) -> list[str]:
    """Paths mentioned in a SKILL.md body that nest deeper than one level."""
    return [m for m in _REFERENCE.findall(body) if m.rstrip("/.").count("/") > 1]


def _refuse_links(base: Path, folder: Path, target: Path) -> None:
    if folder.is_symlink() or target.is_symlink() or not target.resolve().is_relative_to(base):
        raise SkillError(f"resource {target.name!r} refused: it resolves outside the skill")


def _read_bytes(target: Path, rel: object, max_bytes: int) -> bytes:
    # O_NONBLOCK: opening a FIFO must not hang; the regular-file check below then refuses it
    flags = os.O_RDONLY | os.O_NONBLOCK | getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(target, flags)
    except OSError as exc:
        raise SkillError(f"resource {rel!r} cannot be read: {exc.strerror}") from exc
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise SkillError(f"resource {rel!r} refused: not a regular file")
        if info.st_size > max_bytes:
            raise SkillError(f"resource {rel!r} refused: larger than {max_bytes} bytes")
        with os.fdopen(fd, "rb") as handle:
            fd = -1
            return handle.read(max_bytes + 1)
    finally:
        if fd >= 0:
            os.close(fd)


def read_text(skill_dir: Path, rel: object, max_bytes: int = DEFAULT_MAX_BYTES) -> str:
    sub, name = check_rel(rel)
    base = skill_dir.resolve()
    folder, target = base / sub, base / sub / name
    _refuse_links(base, folder, target)
    data = _read_bytes(target, rel, max_bytes)
    try:
        if b"\0" in data or len(data) > max_bytes:
            raise ValueError("binary or oversize")
        return data.decode("utf-8")
    except ValueError as exc:
        raise SkillError(f"resource {rel!r} refused: not UTF-8 text") from exc
