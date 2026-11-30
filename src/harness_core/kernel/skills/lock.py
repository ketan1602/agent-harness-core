"""skills.lock.json: skill name -> sha256 pin of its SKILL.md, updated atomically. Format:
{"version": 1, "skills": {"<name>": "<64 hex chars>"}}. Single writer, no cross-process locking."""

from __future__ import annotations

import json
import re
from pathlib import Path

from harness_core.kernel.fsutil import atomic_write
from harness_core.kernel.skills.errors import SkillError
from harness_core.kernel.skills.spec import check_name

LOCK_FILENAME = "skills.lock.json"
_PIN = re.compile(r"[0-9a-f]{64}")


class SkillLock:
    def __init__(self, path: str | Path) -> None:
        self._path = Path(path)

    @classmethod
    def in_directory(cls, directory: str | Path) -> SkillLock:
        return cls(Path(directory) / LOCK_FILENAME)

    @property
    def path(self) -> Path:
        return self._path

    def pins(self) -> dict[str, str]:
        """Missing file means no skills. Anything malformed is a loud error, never partial."""
        if not self._path.exists():
            return {}
        try:
            doc = json.loads(self._path.read_text())
            skills = doc["skills"]
            if doc["version"] != 1 or not isinstance(skills, dict):
                raise ValueError("unsupported layout")
            for name, pin in skills.items():
                check_name(name)
                if not isinstance(pin, str) or not _PIN.fullmatch(pin):
                    raise ValueError(f"bad pin for {name!r}")
        except (OSError, ValueError, KeyError, TypeError, SkillError) as exc:
            raise SkillError(f"lock file {self._path.name} is malformed: {exc}") from exc
        return dict(skills)

    def set(self, name: str, pin: str) -> None:
        check_name(name)
        if not _PIN.fullmatch(pin):
            raise SkillError(f"skill '{name}': pin must be a lowercase sha256 hex digest")
        skills = {**self.pins(), name: pin}
        doc = {"version": 1, "skills": dict(sorted(skills.items()))}
        atomic_write(self._path, json.dumps(doc, indent=2) + "\n")
