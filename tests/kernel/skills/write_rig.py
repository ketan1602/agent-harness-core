"""Test rig: the real loop wired with the three skill tools over a temporary skills directory."""

from harness_core.kernel.approvals import InMemoryApprovals
from harness_core.kernel.loop import build_loop
from harness_core.kernel.skills import (
    LoadSkill,
    ReadSkillResource,
    SkillIndex,
    SkillLock,
    WriteSkill,
)
from harness_core.kernel.tools import ToolRegistry
from harness_core.kernel.trace import InMemoryTelemetry

from ..loop.helpers import ScriptedProvider

ARGS = {
    "name": "release-notes",
    "description": "Drafts release notes. Use when asked for a changelog.",
    "body": "1. Collect merged changes.\n2. See references/format.md. WRITTEN-BODY",
    "resources": {"references/format.md": "FORMAT-TEXT", "scripts/render.py": "print('x')\n"},
}


class Rig:
    def __init__(self, root, replies, limits=None, **loop_kw):
        self.root, self.approvals = root, InMemoryApprovals()
        self.lock = SkillLock.in_directory(root)
        self.index = SkillIndex.from_directory(root, self.lock)
        self.write = WriteSkill(self.index, self.lock, limits)
        self.tools = ToolRegistry(
            [self.write, LoadSkill(self.index), ReadSkillResource(self.index)]
        )
        loop_kw.setdefault("allow", ["write_skill", "load_skill", "read_skill_resource"])
        self.loop = build_loop(
            ScriptedProvider(*replies),
            self.tools,
            InMemoryTelemetry(),
            approvals=self.approvals,
            **loop_kw,
        )

    def approve(self, res, granted=True):
        self.approvals.decide(res.approval_request_id, "alice", granted)
        return self.loop.resume(res)
