from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class CheckpointRecord:
    run_id: str
    agent_name: str
    state: dict
    created_at: str


@dataclass
class ApprovalRecord:
    gate_id: str
    run_id: str
    prompt: str
    status: str  # pending | approved | rejected
    created_at: str
    decided_at: str | None = None
    decided_by: str | None = None


class CheckpointStoreBase(ABC):
    @abstractmethod
    async def save(self, run_id: str, agent_name: str, state: dict) -> None: ...
    @abstractmethod
    async def load(self, run_id: str) -> CheckpointRecord | None: ...
    @abstractmethod
    async def delete(self, run_id: str) -> None: ...
    @abstractmethod
    async def ready(self) -> bool: ...


class CircuitBreakerBase(ABC):
    @abstractmethod
    async def record_success(self, key: str) -> None: ...
    @abstractmethod
    async def record_failure(self, key: str) -> None: ...
    @abstractmethod
    async def is_open(self, key: str) -> bool: ...
    @abstractmethod
    async def ready(self) -> bool: ...


class EpisodicStoreBase(ABC):
    @abstractmethod
    async def upsert(self, run_id: str, text: str, metadata: dict,
                     vector: list[float] | None = None) -> None: ...
    @abstractmethod
    async def search(self, query: str, limit: int = 5) -> list[dict]: ...
    @abstractmethod
    async def ready(self) -> bool: ...


class KnowledgeGraphBase(ABC):
    @abstractmethod
    async def upsert_node(self, label: str, props: dict) -> None: ...
    @abstractmethod
    async def query(self, cypher: str, params: dict | None = None) -> list[dict]: ...
    @abstractmethod
    async def ready(self) -> bool: ...


class ApprovalStoreBase(ABC):
    @abstractmethod
    async def create(self, gate_id: str, run_id: str, prompt: str) -> ApprovalRecord: ...
    @abstractmethod
    async def get(self, gate_id: str) -> ApprovalRecord | None: ...
    @abstractmethod
    async def decide(self, gate_id: str, status: str, decided_by: str) -> None: ...
    @abstractmethod
    async def ready(self) -> bool: ...


class AuditEventBusBase(ABC):
    @abstractmethod
    async def publish(self, event: dict) -> None: ...
    @abstractmethod
    async def ready(self) -> bool: ...
