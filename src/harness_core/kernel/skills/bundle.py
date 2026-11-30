"""Builds and validates the content of an agent-authored skill: secrets scrubbed from every field,
size caps enforced, resources confined to one level under references/scripts/assets, and the
generated SKILL.md round-tripped through the same parser the index uses."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

import yaml

from harness_core.kernel.scrub import scrub_text
from harness_core.kernel.skills.errors import SkillError
from harness_core.kernel.skills.resources import check_rel, deep_references
from harness_core.kernel.skills.spec import check_name, parse_skill


@dataclass(frozen=True)
class WriteLimits:
    max_body_chars: int = 20_000
    max_resources: int = 20
    max_resource_bytes: int = 65_536
    max_total_bytes: int = 262_144


@dataclass(frozen=True)
class Bundle:
    name: str
    skill_md: str
    resources: dict[str, str]
    redactions: int


class _Scrubber:
    def __init__(self) -> None:
        self.count = 0

    def __call__(self, text: str) -> str:
        clean = scrub_text(text)
        self.count += clean != text
        return clean


def _resources(raw: Any, scrub: _Scrubber, limits: WriteLimits) -> dict[str, str]:
    if not isinstance(raw, Mapping) or not all(
        isinstance(k, str) and isinstance(v, str) for k, v in raw.items()
    ):
        raise SkillError("'resources' must map relative paths to text")
    if len(raw) > limits.max_resources:
        raise SkillError(f"too many resources (max {limits.max_resources})")
    out = {}
    for path, text in raw.items():
        check_rel(path)
        out[path] = scrub(text)
        if "\0" in text or len(out[path].encode()) > limits.max_resource_bytes:
            raise SkillError(f"resource {path!r} is binary or larger than the size cap")
    return out


def build(arguments: Mapping[str, Any], limits: WriteLimits) -> Bundle:
    scrub = _Scrubber()
    name = check_name(scrub(arguments["name"]))
    description = scrub(arguments["description"])
    body = scrub(arguments["body"]).strip("\n")
    resources = _resources(arguments.get("resources") or {}, scrub, limits)
    if not body.strip() or len(body) > limits.max_body_chars:
        raise SkillError(
            f"skill '{name}': body must be non-empty and at most {limits.max_body_chars} characters"
        )
    if deep_references(body):
        raise SkillError(f"skill '{name}': file references must be one level deep")
    head = yaml.safe_dump(
        {"name": name, "description": description}, sort_keys=False, allow_unicode=True, width=10**6
    )
    text = f"---\n{head}---\n{body}\n"
    parse_skill(text, name)  # the exact text we write must be what the index will accept
    total = len(text.encode()) + sum(len(t.encode()) for t in resources.values())
    if total > limits.max_total_bytes:
        raise SkillError(f"skill '{name}': total size exceeds {limits.max_total_bytes} bytes")
    return Bundle(name, text, resources, scrub.count)
