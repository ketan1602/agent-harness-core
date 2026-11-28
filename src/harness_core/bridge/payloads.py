"""The application-side port: everything a run needs that must never enter the engine.

The task text, the model provider, the tools, the policy and the checkpoint store belong to
the application. The engine journal only ever holds ids, hashes, counts and usage; checkpoint
keys and records (messages, tool results, approval records) live in the store returned here.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from harness_core.kernel.protocols import CheckpointStore, Policy, Provider, ToolRegistry


@dataclass(frozen=True)
class Capabilities:
    provider: Provider
    tools: ToolRegistry
    policy: Policy


class RunPayloads(Protocol):
    def task(self, run_id: str) -> str:
        """The task text of the run. LookupError for an unknown run."""

    def capabilities(self, run_id: str) -> Capabilities: ...

    def checkpoints(self, run_id: str) -> CheckpointStore:
        """Durable and shared by every worker (a crash resume reads what another one wrote)."""


CapabilityFactory = Callable[[str], Capabilities]
