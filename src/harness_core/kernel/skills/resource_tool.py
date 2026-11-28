"""read_skill_resource(skill, path): level 3, a text file from one skill's references/, scripts/
or assets/. Read tier. Scripts come back as text and are never run by this tool."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, ClassVar

from harness_core.kernel.skills.errors import SkillError
from harness_core.kernel.skills.index import SkillIndex
from harness_core.kernel.skills.resources import DEFAULT_MAX_BYTES, read_text
from harness_core.kernel.tools.base import SchemaTool
from harness_core.kernel.tools.errors import ToolError


class ReadSkillResource(SchemaTool):
    name = "read_skill_resource"
    description = (
        "Read one text file of a skill, as '<references|scripts|assets>/<file>' (one level deep, "
        "as referenced from the skill's instructions). Scripts are returned as text, never run."
    )
    parameters: ClassVar[dict] = {
        "type": "object",
        "additionalProperties": False,
        "required": ["skill", "path"],
        "properties": {"skill": {"type": "string"}, "path": {"type": "string"}},
    }

    def __init__(self, index: SkillIndex, max_bytes: int = DEFAULT_MAX_BYTES, **kw: Any) -> None:
        super().__init__(**kw)
        self._index, self._max_bytes = index, max_bytes

    def execute(self, arguments: Mapping[str, Any]) -> str:
        try:
            root = self._index.skill_dir(arguments["skill"])
            return read_text(root, arguments["path"], self._max_bytes)
        except SkillError as exc:
            raise ToolError(str(exc)) from exc
