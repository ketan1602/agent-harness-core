from __future__ import annotations

from harness_core.logger import get_logger
from harness_core.stores.base import KnowledgeGraphBase

logger = get_logger(__name__)


class NullKnowledgeGraph(KnowledgeGraphBase):
    async def upsert_node(self, label: str, props: dict) -> None:
        pass

    async def query(self, cypher: str, params: dict | None = None) -> list[dict]:
        return []

    async def ready(self) -> bool:
        return True


class Neo4jKnowledgeGraph(KnowledgeGraphBase):
    def __init__(self, uri: str, auth: tuple[str, str]) -> None:
        self._uri = uri
        self._auth = auth
        self._driver = None

    async def _get_driver(self):
        if self._driver is None:
            import neo4j
            self._driver = neo4j.AsyncGraphDatabase.driver(self._uri, auth=self._auth)
        return self._driver

    async def upsert_node(self, label: str, props: dict) -> None:
        driver = await self._get_driver()
        id_val = props.get("id") or props.get("run_id") or props.get("name")
        if not id_val:
            raise ValueError("Node props must include 'id', 'run_id', or 'name' for upsert key")
        set_clause = ", ".join(f"n.{k} = ${k}" for k in props)
        cypher = (
            f"MERGE (n:{label} {{id: $id_val}}) "
            f"ON CREATE SET {set_clause} "
            f"ON MATCH SET {set_clause}"
        )
        async with driver.session() as session:
            await session.run(cypher, id_val=str(id_val), **props)
        logger.info("kg_node_upserted", label=label, id=str(id_val))

    async def query(self, cypher: str, params: dict | None = None) -> list[dict]:
        driver = await self._get_driver()
        async with driver.session() as session:
            result = await session.run(cypher, **(params or {}))
            return [record.data() async for record in result]

    async def ready(self) -> bool:
        try:
            driver = await self._get_driver()
            async with driver.session() as session:
                await session.run("RETURN 1")
            return True
        except Exception:  # noqa: BLE001
            return False

    async def close(self) -> None:
        if self._driver is not None:
            await self._driver.close()
