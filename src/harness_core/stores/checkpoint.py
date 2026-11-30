from __future__ import annotations

import json

from harness_core.logger import get_logger
from harness_core.stores.base import CheckpointRecord, CheckpointStoreBase

logger = get_logger(__name__)

_CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS harness_checkpoints (
    run_id      TEXT PRIMARY KEY,
    agent_name  TEXT NOT NULL,
    state       JSONB NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
)
"""


class NullCheckpointStore(CheckpointStoreBase):
    async def save(self, run_id: str, agent_name: str, state: dict) -> None:
        pass

    async def load(self, run_id: str) -> CheckpointRecord | None:
        return None

    async def delete(self, run_id: str) -> None:
        pass

    async def ready(self) -> bool:
        return True


class PostgresCheckpointStore(CheckpointStoreBase):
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

    async def save(self, run_id: str, agent_name: str, state: dict) -> None:
        pool = await self._pool_or_create()
        async with pool.acquire() as conn:
            await conn.execute(
                """INSERT INTO harness_checkpoints (run_id, agent_name, state)
                   VALUES ($1, $2, $3::jsonb)
                   ON CONFLICT (run_id) DO UPDATE SET state = $3::jsonb""",
                run_id, agent_name, json.dumps(state),
            )
        logger.info("checkpoint_saved", run_id=run_id, agent=agent_name)

    async def load(self, run_id: str) -> CheckpointRecord | None:
        pool = await self._pool_or_create()
        async with pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT * FROM harness_checkpoints WHERE run_id = $1", run_id,
            )
        if row is None:
            return None
        return CheckpointRecord(
            run_id=row["run_id"],
            agent_name=row["agent_name"],
            state=json.loads(row["state"]),
            created_at=row["created_at"].isoformat(),
        )

    async def delete(self, run_id: str) -> None:
        pool = await self._pool_or_create()
        async with pool.acquire() as conn:
            await conn.execute(
                "DELETE FROM harness_checkpoints WHERE run_id = $1", run_id,
            )

    async def ready(self) -> bool:
        try:
            pool = await self._pool_or_create()
            async with pool.acquire() as conn:
                await conn.fetchval("SELECT 1")
            return True
        except Exception:  # noqa: BLE001
            return False
