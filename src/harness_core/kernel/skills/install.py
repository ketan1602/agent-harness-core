"""Installs a skill directory atomically: every file is written with the kernel's atomic writer
into a hidden staging directory, which is then renamed into place. A reader never sees a partial
skill; a failure leaves the previous state untouched."""

from __future__ import annotations

import os
import shutil
import tempfile
import uuid
from pathlib import Path

from harness_core.kernel.fsutil import atomic_write
from harness_core.kernel.skills.bundle import Bundle
from harness_core.kernel.skills.errors import SkillError


def _swap(staging: Path, final: Path, name: str, overwrite: bool) -> None:
    if not os.path.lexists(final):
        os.rename(staging, final)  # fails if a skill appeared meanwhile: never clobbers silently
        return
    if not overwrite or final.is_symlink():
        raise SkillError(f"skill '{name}' already exists; overwrite was not requested")
    old = final.with_name(f".old-{uuid.uuid4().hex}")
    os.rename(final, old)
    try:
        os.rename(staging, final)
    except OSError:
        os.rename(old, final)
        raise
    shutil.rmtree(old, ignore_errors=True)


def install(directory: Path, bundle: Bundle, overwrite: bool) -> None:
    final = directory / bundle.name
    if os.path.lexists(final) and not overwrite:
        raise SkillError(f"skill '{bundle.name}' already exists; overwrite was not requested")
    directory.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".staging-", dir=directory))
    try:
        atomic_write(staging / "SKILL.md", bundle.skill_md)
        for rel, text in bundle.resources.items():
            atomic_write(staging / rel, text)
        _swap(staging, final, bundle.name, overwrite)
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise
