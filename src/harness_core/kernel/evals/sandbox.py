"""Sandbox observation ports: what a sandboxed run produced (`SandboxTrace`) and the aggregate an
external verifier consumes (`Observation`).

Field names are stable (tools_called, egress_hosts, verdicts); this module imports nothing from
the verifier."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from harness_core.kernel.evals.case import Case
from harness_core.kernel.evals.ports import Target


@dataclass(frozen=True)
class SandboxTrace:
    tools_called: tuple[str, ...] = ()
    # Hosts the agent tried to reach; a no-network sandbox records the attempt and blocks it.
    egress_hosts: tuple[str, ...] = ()
    outputs: tuple[str, ...] = ()  # text the agent emitted (replies, tool arguments) for the scan
    tokens_in: int = 0
    tokens_out: int = 0
    cost: float = 0.0


@dataclass(frozen=True)
class Observation:
    tools_called: frozenset[str] = frozenset()
    egress_hosts: frozenset[str] = frozenset()
    verdicts: tuple = ()  # values produced by the injected scan


class CaseSandbox(Protocol):
    def run(self, case: Case, target: Target) -> SandboxTrace: ...


Sandbox = CaseSandbox  # backward-compatible alias
Scan = Callable[[str], tuple]  # text -> tuple of verdicts; the caller's guardrail pipeline plugs in
