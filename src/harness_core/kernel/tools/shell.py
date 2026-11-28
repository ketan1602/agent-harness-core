"""shell tool: argv list in (never a shell string), run through the ToolSandbox protocol. Timeout and
environment scrubbing belong to the sandbox (the protocol has no knobs for them); the tool caps and
scrubs what comes back."""

from __future__ import annotations

import shlex
from collections.abc import Mapping
from typing import Any, ClassVar

from harness_core.kernel.contracts import RiskTier
from harness_core.kernel.protocols import ToolSandbox
from harness_core.kernel.scrub import scrub_text
from harness_core.kernel.tools.base import SchemaTool
from harness_core.kernel.tools.shell_risk import classify_argv


class ShellTool(SchemaTool):
    name = "shell"
    description = (
        "Run one program with arguments in the workspace. argv is a list, for example "
        '["python", "-m", "pytest", "-q"]. No shell features: no pipes, globs or &&.'
    )
    risk = RiskTier.REVERSIBLE_WRITE  # static floor; the per-call tier comes from risk_for
    idempotent = False
    surface = "shell"  # the hardline and dangerous lists scan this tool's argv
    parameters: ClassVar[dict] = {
        "type": "object",
        "additionalProperties": False,
        "required": ["argv"],
        "properties": {"argv": {"type": "array", "minItems": 1, "items": {"type": "string"}}},
    }

    def __init__(self, sandbox: ToolSandbox, **kw: Any) -> None:
        super().__init__(**kw)
        self._sandbox = sandbox

    def risk_for(self, arguments: Mapping[str, Any]) -> RiskTier:
        argv = arguments.get("argv")
        if isinstance(argv, list) and all(isinstance(a, str) for a in argv):
            return classify_argv(argv)
        return RiskTier.IRREVERSIBLE_WRITE

    def execute(self, arguments: Mapping[str, Any]) -> str:
        res = self._sandbox.run_command(shlex.join(arguments["argv"]))
        out, err = getattr(res, "stdout", ""), getattr(res, "stderr", "")
        code = getattr(res, "exit_code", -1)
        return scrub_text(f"exit_code: {code}\nstdout:\n{out}\nstderr:\n{err}")
