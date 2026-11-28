"""Hierarchical instruction loader: organization -> profile -> repository. Instructions are model context only.
They are rendered into the system prompt and never reach policy, floors or limits, so no instruction text can loosen a rule.
Merge: a keyed section (yaml key or markdown '## heading') from a later layer replaces the earlier one, lists concatenate in layer order,
plain text is concatenated under a layer header."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

LEVELS = ("organization", "profile", "repository")
TRUSTED_ORIGINS = frozenset(
    {"operator", "file"}
)  # authored config; never tool output, model output or fetched content
_KINDS = ("text", "markdown", "yaml")
_TOOL_WRAPPER = "<tool_output"


class InstructionError(ValueError):
    """A layer was malformed or came from a source that may not carry instructions."""


@dataclass(frozen=True)
class Layer:
    level: str
    name: str
    text: str
    kind: str = "text"
    origin: str = "operator"

    def __post_init__(self) -> None:
        if self.origin not in TRUSTED_ORIGINS or _TOOL_WRAPPER in self.text:
            raise InstructionError(
                f"layer '{self.name}': untrusted content cannot be an instruction layer (origin={self.origin})"
            )
        if self.level not in LEVELS or self.kind not in _KINDS:
            raise InstructionError(
                f"layer '{self.name}': unknown level '{self.level}' or kind '{self.kind}'"
            )

    @classmethod
    def from_path(cls, level: str, path: str | Path) -> Layer:
        p = Path(path)
        kind = {".yaml": "yaml", ".yml": "yaml", ".md": "markdown"}.get(p.suffix.lower(), "text")
        return cls(level, p.name, p.read_text(encoding="utf-8"), kind, origin="file")


def _yaml(text: str) -> tuple[dict[str, Any], str]:
    data = yaml.safe_load(text) or {}
    if not isinstance(data, dict):
        raise InstructionError("yaml layer must be a mapping of section to text or list")
    return {str(k): v for k, v in data.items()}, ""


def _markdown(text: str) -> tuple[dict[str, Any], str]:
    parts = re.split(r"^##\s+(.+)$", text, flags=re.MULTILINE)
    return {parts[i].strip(): parts[i + 1].strip() for i in range(1, len(parts) - 1, 2)}, parts[
        0
    ].strip()


_PARSERS: dict[str, Callable[[str], tuple[dict[str, Any], str]]] = {
    "yaml": _yaml,
    "markdown": _markdown,
    "text": lambda t: ({}, t.strip()),
}


def _combine(old: Any, new: Any) -> Any:
    return [*old, *new] if isinstance(old, list) and isinstance(new, list) else new


def _render(sections: dict[str, Any], plain: list[str]) -> str:
    out = []
    for key, value in sections.items():
        body = "\n".join(f"- {v}" for v in value) if isinstance(value, list) else str(value).strip()
        out.append(f"## {key}\n{body}")
    return "\n\n".join([*out, *plain])


def merge_layers(layers: Iterable[Layer]) -> str:
    """Deterministic: layers are ordered by level (stable within a level), so the result does not depend on argument order across levels."""
    sections: dict[str, Any] = {}
    plain: list[str] = []
    for layer in sorted(layers, key=lambda x: LEVELS.index(x.level)):
        keyed, free = _PARSERS[layer.kind](layer.text)
        for key, value in keyed.items():
            sections[key] = _combine(sections.get(key), value)
        if free:
            plain.append(f"# [{layer.level}: {layer.name}]\n{free}")
    return _render(sections, plain)
