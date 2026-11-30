from __future__ import annotations

from datetime import UTC, datetime

from harness_core.logger import get_logger
from harness_core.stores.base import ApprovalRecord, ApprovalStoreBase

logger = get_logger(__name__)

_CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS harness_approvals (
    gate_id     TEXT PRIMARY KEY,
    run_id      TEXT NOT NULL,
    prompt      TEXT NOT NULL,
    status      TEXT NOT NULL DEFAULT 'pending',
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    decided_at  TIMESTAMPTZ,
    decided_by  TEXT
)
"""


class NullApprovalStore(ApprovalStoreBase):
    async def create(self, gate_id: str, run_id: str, prompt: str) -> ApprovalRecord:
        return ApprovalRecord(
            gate_id=gate_id, run_id=run_id, prompt=prompt, status="pending",
            created_at=datetime.now(UTC).isoformat(),
        )

    async def get(self, gate_id: str) -> ApprovalRecord | None:
        return None

    async def decide(self, gate_id: str, status: str, decided_by: str) -> None:
        pass

    async def ready(self) -> bool:
        return True


class PostgresApprovalStore(ApprovalStoreBase):
    def __init__(self, postgres_url: str) -> None:
        self._url = postgres_url
        self._pool = None

    async def _pool_or_create(self):
        if self._pool is None:
            import asyncpg
            self._pool = await asyncpg.create_pool(self._url)
            async with self._pool.acquire() as conn:
                await conn.execute(_CREATE_TABLE)
        return self._pool

    async def create(self, gate_id: str, run_id: str, prompt: str) -> ApprovalRecord:
        pool = await self._pool_or_create()
        now = datetime.now(UTC)
        async with pool.acquire() as conn:
            await conn.execute(
                """INSERT INTO harness_approvals (gate_id, run_id, prompt, created_at)
                   VALUES ($1, $2, $3, $4)
                   ON CONFLICT (gate_id) DO NOTHING""",
                gate_id, run_id, prompt, now,
            )
        logger.info("approval_created", gate_id=gate_id, run_id=run_id)
        return ApprovalRecord(gate_id=gate_id, run_id=run_id, prompt=prompt,
                              status="pending", created_at=now.isoformat())

    async def get(self, gate_id: str) -> ApprovalRecord | None:
        pool = await self._pool_or_create()
        async with pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT * FROM harness_approvals WHERE gate_id = $1", gate_id,
            )
        if row is None:
            return None
        return ApprovalRecord(
            gate_id=row["gate_id"], run_id=row["run_id"], prompt=row["prompt"],
            status=row["status"], created_at=row["created_at"].isoformat(),
            decided_at=row["decided_at"].isoformat() if row["decided_at"] else None,
            decided_by=row["decided_by"],
        )

    async def decide(self, gate_id: str, status: str, decided_by: str) -> None:
        pool = await self._pool_or_create()
        async with pool.acquire() as conn:
            await conn.execute(
                """UPDATE harness_approvals
                   SET status = $2, decided_at = NOW(), decided_by = $3
                   WHERE gate_id = $1""",
                gate_id, status, decided_by,
            )
        logger.info("approval_decided", gate_id=gate_id, status=status, decided_by=decided_by)

    async def ready(self) -> bool:
        try:
            pool = await self._pool_or_create()
            async with pool.acquire() as conn:
                await conn.fetchval("SELECT 1")
            return True
        except Exception:  # noqa: BLE001
            return False
