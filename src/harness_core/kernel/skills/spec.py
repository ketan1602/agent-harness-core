"""Agent Skills format: SKILL.md frontmatter parsing and validation. Every violation is a
SkillError naming the skill. `allowed-tools` is parsed into a tuple of tokens and nothing more."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import yaml

from harness_core.kernel.skills.errors import SkillError
from harness_core.logger import get_logger

log = get_logger(__name__)

NAME_MAX = 64
DESCRIPTION_MAX = 1024
COMPATIBILITY_MAX = 500
# lowercase alphanumerics in hyphen-separated runs: no leading, trailing or double hyphen
_NAME = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
_FRONT = re.compile(r"\A---[ \t]*\r?\n(?:(.*?)\r?\n)?---[ \t]*(?:\r?\n|\Z)", re.DOTALL)
_TOOL = re.compile(r"(?:[^\s(]|\([^)]*\))+")


@dataclass(frozen=True)
class Parsed:
    description: str
    body: str
    license: str | None = None
    compatibility: str | None = None
    metadata: dict[str, str] | None = None
    allowed_tools: tuple[str, ...] = ()


def check_name(name: Any) -> str:
    if not isinstance(name, str) or not _NAME.fullmatch(name) or len(name) > NAME_MAX:
        raise SkillError(
            f"skill {name!r}: name must be 1-{NAME_MAX} characters of lowercase letters, digits "
            "and single hyphens, not starting or ending with a hyphen"
        )
    return name


def _text(skill: str, field: str, value: Any, cap: int) -> str:
    if not isinstance(value, str) or not value.strip():
        raise SkillError(f"skill '{skill}': '{field}' must be a non-empty string")
    if len(value.strip()) > cap:
        raise SkillError(f"skill '{skill}': '{field}' exceeds {cap} characters")
    return value.strip()


def _metadata(skill: str, value: Any) -> dict[str, str]:
    ok = isinstance(value, dict) and all(
        isinstance(k, str) and isinstance(v, str) for k, v in value.items()
    )
    if not ok:
        raise SkillError(f"skill '{skill}': 'metadata' must map string keys to string values")
    return dict(value)


def _tools(skill: str, value: Any) -> tuple[str, ...]:
    if not isinstance(value, str):
        raise SkillError(f"skill '{skill}': 'allowed-tools' must be a space-separated string")
    return tuple(_TOOL.findall(value))


_OPTIONAL: dict[str, tuple[str, Callable[[str, Any], Any]]] = {
    "license": ("license", lambda s, v: _text(s, "license", v, DESCRIPTION_MAX)),
    "compatibility": (
        "compatibility",
        lambda s, v: _text(s, "compatibility", v, COMPATIBILITY_MAX),
    ),
    "metadata": ("metadata", _metadata),
    "allowed-tools": ("allowed_tools", _tools),
}


def split(skill: str, text: str) -> tuple[dict, str]:
    match = _FRONT.match(text)
    if match is None:
        raise SkillError(f"skill '{skill}': SKILL.md must start with a YAML frontmatter block")
    try:
        head = yaml.safe_load(match.group(1) or "")
    except yaml.YAMLError as exc:
        raise SkillError(f"skill '{skill}': frontmatter is not valid YAML: {exc}") from exc
    if not isinstance(head, dict):
        raise SkillError(f"skill '{skill}': frontmatter must be a mapping")
    return head, text[match.end() :].lstrip("\n")


def parse_skill(text: str, dirname: str) -> Parsed:
    """Validate SKILL.md `text` for the skill directory `dirname`."""
    head, body = split(dirname, text)
    if head.get("name") != dirname:
        raise SkillError(f"skill '{dirname}': frontmatter name must equal the directory name")
    fields = {
        attr: check(dirname, head[key]) for key, (attr, check) in _OPTIONAL.items() if key in head
    }
    unknown = sorted(set(head) - set(_OPTIONAL) - {"name", "description"})
    if unknown:
        log.warning("skill_unknown_frontmatter", skill=dirname, keys=[str(k) for k in unknown])
    description = _text(dirname, "description", head.get("description"), DESCRIPTION_MAX)
    return Parsed(description=description, body=body, **fields)
