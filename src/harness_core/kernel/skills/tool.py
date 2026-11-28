"""load_skill(name): the read-tier tool that discloses a skill body on demand (level 2). The
bounded catalogue (name + description) rides in the tool description (level 1)."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, ClassVar

from harness_core.kernel.skills.catalogue import DEFAULT_CATALOGUE_CHARS
from harness_core.kernel.skills.index import SkillError, SkillIndex
from harness_core.kernel.tools.base import SchemaTool
from harness_core.kernel.tools.errors import ToolError


class LoadSkill(SchemaTool):
    name = "load_skill"
    parameters: ClassVar[dict] = {
        "type": "object",
        "additionalProperties": False,
        "required": ["name"],
        "properties": {"name": {"type": "string"}},
    }

    def __init__(
        self, index: SkillIndex, catalogue_chars: int = DEFAULT_CATALOGUE_CHARS, **kw: Any
    ) -> None:
        super().__init__(**kw)
        self._index, self._catalogue_chars = index, catalogue_chars

    @property
    def description(self) -> str:  # type: ignore[override]
        """Rendered per call so a skill written during the run becomes visible."""
        lines = self._index.render_catalogue(self._catalogue_chars)
        if not lines:
            return "Load a skill by name. No skills are available."
        return f"Load the full instructions of one skill by name. Available skills:\n{lines}"

    def execute(self, arguments: Mapping[str, Any]) -> str:
        try:
            return self._index.body(arguments["name"])
        except SkillError as exc:
            raise ToolError(str(exc)) from exc
