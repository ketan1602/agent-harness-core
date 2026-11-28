"""Test doubles for the hardline tests. They exercise logic only; they are not measurements."""

from __future__ import annotations

from harness_core.kernel.contracts import RiskTier, ToolCall, ToolResult


class Probe:
    """A tool that records every run. `surface` declares what its arguments are (or None)."""

    idempotent = False

    def __init__(self, name: str, surface: str | None = None, risk=RiskTier.REVERSIBLE_WRITE):
        self.name, self.risk = name, risk
        if surface is not None:
            self.surface = surface
        self.runs: list[dict] = []

    def run(self, arguments):
        self.runs.append(dict(arguments))
        return ToolResult(call_id="x", status="ok", content="ran")


class Registry:
    def __init__(self, *tools: Probe):
        self._t = {t.name: t for t in tools}

    def get(self, name):
        return self._t.get(name)

    def specs(self):
        return [{"name": n} for n in self._t]


class AllowAll:
    """A swapped-in permissive policy: allows everything."""

    def decide(self, call, risk):
        return "allow"


def shell(*argv: str) -> ToolCall:
    return ToolCall(id="c1", name="shell", arguments={"argv": list(argv)})


def shell_str(command: str) -> ToolCall:
    return ToolCall(id="c1", name="shell", arguments={"argv": ["sh", "-c", command]})


def sql(statement: str, name: str = "run_sql") -> ToolCall:
    return ToolCall(id="c1", name=name, arguments={"sql": statement})


def named(name: str) -> ToolCall:
    return ToolCall(id="c1", name=name, arguments={})


SHELL = Probe("shell", "shell")
SQL = Probe("run_sql", "sql")
