"""Skill index: `<name>/SKILL.md` directories (the open Agent Skills layout). Only allow-listed,
hash-pinned skills are indexed, and only discovery data is held; the body is read from disk on
demand and re-verified against the pin each time (progressive disclosure)."""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from pathlib import Path

from harness_core.kernel.skills import catalogue
from harness_core.kernel.skills.errors import SkillError
from harness_core.kernel.skills.lock import SkillLock
from harness_core.kernel.skills.meta import SkillMeta
from harness_core.kernel.skills.resources import deep_references
from harness_core.kernel.skills.spec import check_name, parse_skill
from harness_core.logger import get_logger

log = get_logger(__name__)

RECOMMENDED_BODY_TOKENS = 5000  # about 4 characters per token, as the kernel's estimator assumes
RECOMMENDED_BODY_LINES = 500

__all__ = ["SkillError", "SkillIndex", "SkillMeta"]


class SkillIndex:
    """`allow` maps skill name to the sha256 of its SKILL.md (the pin). A listed skill that is
    missing, changed, mislabelled or not valid per the format fails loudly at construction."""

    def __init__(self, directory: str | Path, allow: Mapping[str, str]) -> None:
        self.directory = Path(directory)
        self._metas: dict[str, SkillMeta] = {}
        for name, pin in allow.items():
            self.register(name, pin)

    @classmethod
    def from_directory(cls, directory: str | Path, lock: SkillLock | None = None) -> SkillIndex:
        """Allow-list and pins come from the lock file (default: skills.lock.json inside)."""
        return cls(directory, (lock or SkillLock.in_directory(directory)).pins())

    def register(self, name: str, pin: str) -> SkillMeta:
        """Allow-list one skill under `pin`; it must exist on disk, match the pin and be valid.
        Trusted code only: tools never expose this to the model."""
        check_name(name)
        path = self.directory / name / "SKILL.md"
        parsed = parse_skill(self._read(path, name, pin), name)
        meta = SkillMeta(
            name,
            parsed.description,
            path,
            pin,
            parsed.license,
            parsed.compatibility,
            parsed.metadata or {},
            parsed.allowed_tools,
        )
        self._metas[name] = meta
        return meta

    @staticmethod
    def _read(path: Path, name: str, pin: str) -> str:
        try:
            data = path.read_bytes()
        except OSError as exc:
            raise SkillError(f"skill '{name}': cannot read {path}: {exc}") from exc
        if hashlib.sha256(data).hexdigest() != pin:
            raise SkillError(f"skill '{name}': content does not match its pinned sha256")
        try:
            return data.decode()
        except UnicodeDecodeError as exc:
            raise SkillError(f"skill '{name}': SKILL.md is not UTF-8 text") from exc

    def _get(self, name: str) -> SkillMeta:
        meta = self._metas.get(name)
        if meta is None:
            raise SkillError(f"unknown skill '{name}'")
        return meta

    def meta(self, name: str) -> SkillMeta:
        return self._get(name)

    def catalog(self) -> list[tuple[str, str]]:
        return [(m.name, m.description) for m in self._metas.values()]

    def render_catalogue(self, max_chars: int = catalogue.DEFAULT_CATALOGUE_CHARS) -> str:
        return catalogue.render(self.catalog(), max_chars)

    def body(self, name: str) -> str:
        """Level 2. Re-verified against the pin on every load: the file may change after startup."""
        meta = self._get(name)
        body = parse_skill(self._read(meta.path, name, meta.pin), name).body
        lines = body.count("\n") + 1
        if len(body) // 4 > RECOMMENDED_BODY_TOKENS or lines > RECOMMENDED_BODY_LINES:
            log.warning(
                "skill_body_over_recommended_size", skill=name, chars=len(body), lines=lines
            )
        if deep_references(body):
            log.warning("skill_deep_file_reference", skill=name)
        return body

    def skill_dir(self, name: str) -> Path:
        """Directory of an allow-listed skill whose SKILL.md still matches its pin (level 3)."""
        meta = self._get(name)
        self._read(meta.path, name, meta.pin)
        return meta.path.parent
