"""write_skill: the agent authors a new skill. IRREVERSIBLE_WRITE tier, so the loop's kernel floor
always requires a human approval bound to this exact call (overwrite included) before execute()
runs; an agent-written skill is active only because a person approved it. The text is data: it can
never change a tool grant or a policy decision."""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from typing import Any, ClassVar

from harness_core.kernel.contracts import RiskTier
from harness_core.kernel.skills.bundle import WriteLimits, build
from harness_core.kernel.skills.errors import SkillError
from harness_core.kernel.skills.index import SkillIndex
from harness_core.kernel.skills.install import install
from harness_core.kernel.skills.lock import SkillLock
from harness_core.kernel.tools.base import SchemaTool
from harness_core.kernel.tools.errors import ToolError
from harness_core.logger import get_logger

log = get_logger(__name__)


class WriteSkill(SchemaTool):
    name = "write_skill"
    description = (
        "Create a skill (a directory with SKILL.md) from a name, a description and a body. "
        "Optional 'resources' maps '<references|scripts|assets>/<file>' to text. Requires human "
        "approval; refuses to replace an existing skill unless 'overwrite' is true."
    )
    risk = RiskTier.IRREVERSIBLE_WRITE
    idempotent = False
    parameters: ClassVar[dict] = {
        "type": "object",
        "additionalProperties": False,
        "required": ["name", "description", "body"],
        "properties": {
            "name": {"type": "string"},
            "description": {"type": "string"},
            "body": {"type": "string"},
            "resources": {"type": "object"},
            "overwrite": {"type": "boolean"},
        },
    }

    def __init__(
        self, index: SkillIndex, lock: SkillLock, limits: WriteLimits | None = None, **kw: Any
    ) -> None:
        super().__init__(**kw)
        self._index, self._lock, self._limits = index, lock, limits or WriteLimits()

    def execute(self, arguments: Mapping[str, Any]) -> str:
        try:
            bundle = build(arguments, self._limits)
            install(self._index.directory, bundle, bool(arguments.get("overwrite", False)))
            pin = hashlib.sha256(bundle.skill_md.encode()).hexdigest()
            self._lock.set(bundle.name, pin)
            self._index.register(bundle.name, pin)
        except (SkillError, OSError) as exc:
            log.error("skill_write_failed", error_type=type(exc).__name__)
            raise ToolError(str(exc)) from exc
        log.info(
            "skill_written",
            skill=bundle.name,
            pin=pin[:12],
            resources=len(bundle.resources),
            redacted_fields=bundle.redactions,
        )
        note = f"; {bundle.redactions} field(s) had secrets redacted" if bundle.redactions else ""
        return f"skill '{bundle.name}' written and pinned (sha256 {pin[:12]}){note}"
