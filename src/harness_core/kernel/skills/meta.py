"""What the index holds per skill: discovery data plus the optional spec fields. The body is never
held; `allowed_tools` is descriptive metadata only and grants nothing."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class SkillMeta:
    name: str
    description: str
    path: Path
    pin: str
    license: str | None = None
    compatibility: str | None = None
    metadata: Mapping[str, str] = field(default_factory=dict)
    allowed_tools: tuple[str, ...] = ()
