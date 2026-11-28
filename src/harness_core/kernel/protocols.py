"""Structural Protocols for kernel collaborators. No implementations; modules satisfy these by shape."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, Literal, Protocol

from harness_core.kernel.contracts import (
    ApprovalRequest,
    RiskTier,
    ToolCall,
    ToolResult,
    TraceEvent,
)

Decision = Literal["allow", "ask", "deny"]


class Provider(Protocol):
    def complete(
        self, messages: Sequence[Mapping[str, Any]], tools: Sequence[Mapping[str, Any]]
    ) -> Mapping[str, Any]: ...


class Tool(Protocol):
    name: str
    risk: RiskTier
    idempotent: bool

    def run(self, arguments: Mapping[str, Any]) -> ToolResult: ...


class ToolRegistry(Protocol):
    def get(self, name: str) -> Tool | None: ...
    def specs(self) -> Sequence[Mapping[str, Any]]: ...


class Policy(Protocol):
    def decide(self, call: ToolCall, risk: RiskTier) -> Decision: ...


class Approvals(Protocol):
    def request(self, run_id: str, call: ToolCall, actor: str) -> ApprovalRequest: ...
    def status(self, request_id: str) -> ApprovalRequest: ...
    def decide(
        self, request_id: str, approver: str, granted: bool
    ) -> ApprovalRequest: ...  # raises if approver == actor
    def consume(
        self, request_id: str, call: ToolCall
    ) -> bool: ...  # single use, bound to the call hash


class Context(Protocol):
    def add(self, message: Mapping[str, Any]) -> None: ...
    def messages(self) -> Sequence[Mapping[str, Any]]: ...
    def compact(self) -> None: ...


class ToolSandbox(Protocol):
    """Mirrors the sandbox tool protocol. Distinct from the observation port CaseSandbox (D7)."""

    def run_command(self, cmd: str) -> Any: ...
    def run_code(self, code: str) -> Any: ...
    def upload_file(self, path: str, content: bytes) -> None: ...
    def read_file(self, path: str) -> bytes: ...
    def close(self) -> None: ...


class Telemetry(Protocol):
    def emit(self, event: TraceEvent) -> None: ...
    def count(self, name: str, value: int = 1, **labels: str) -> None: ...


class CheckpointStore(Protocol):
    """The caller's store for checkpoint payloads. Content (messages) lives here, never in the shared trace."""

    def put(self, key: str, payload: dict[str, Any]) -> None: ...
    def get(self, key: str) -> dict[str, Any]: ...
    def latest(self, run_id: str) -> str | None: ...
