"""Runtime plane contracts: how the agent executes, knows, remembers and acts."""
from __future__ import annotations

from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class ExecutionHarness(Protocol):
    async def execute(self, request: dict) -> dict: ...


@runtime_checkable
class KnowledgeHarness(Protocol):
    async def retrieve(self, query: str, scope: str) -> list[dict]: ...


@runtime_checkable
class ContextHarness(Protocol):
    async def assemble(self, request: dict, knowledge: list[dict], memories: list[dict]) -> dict: ...


@runtime_checkable
class MemoryHarness(Protocol):
    async def recall(self, query: str, scope: str) -> list[dict]: ...
    async def remember(self, experience: dict, scope: str) -> str: ...


@runtime_checkable
class ToolHarness(Protocol):
    async def check(self, tool: str, arguments: dict, identity: str) -> dict: ...
    async def invoke(self, tool: str, arguments: dict, identity: str) -> Any: ...


@runtime_checkable
class OrchestrationHarness(Protocol):
    async def route(self, request: dict) -> str: ...
    async def checkpoint(self, run_id: str, state: dict) -> None: ...
    async def load_checkpoint(self, run_id: str) -> dict | None: ...
