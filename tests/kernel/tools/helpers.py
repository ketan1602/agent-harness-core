"""Test doubles for the tools package. These exercise logic only; they are not measurements."""

from __future__ import annotations

from harness_core.kernel.contracts import RiskTier
from harness_core.kernel.tools import SchemaTool


class RecordingSandbox:
    """Records the command strings it is asked to run and answers with a fixed stdout."""

    def __init__(self, stdout: str = "") -> None:
        self.cmds: list[str] = []
        self.stdout = stdout

    def run_command(self, cmd: str):
        self.cmds.append(cmd)
        return type("R", (), {"exit_code": 0, "stdout": self.stdout, "stderr": ""})()


def make_tool(name: str, desc: str, risk: RiskTier = RiskTier.READ) -> SchemaTool:
    """A SchemaTool with an empty object schema whose execute() answers 'ran <name>'."""
    attrs = {
        "name": name,
        "description": desc,
        "parameters": {"type": "object", "properties": {}},
        "risk": risk,
    }
    cls = type(name, (SchemaTool,), attrs)
    cls.execute = lambda self, a: f"ran {self.name}"
    return cls()
