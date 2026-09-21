from __future__ import annotations

import uuid

from harness_core.logger import get_logger
from harness_core.stores.base import EpisodicStoreBase

logger = get_logger(__name__)

_COLLECTION = "harness_episodic"
_VECTOR_SIZE = 1536


class NullEpisodicStore(EpisodicStoreBase):
    async def upsert(self, run_id: str, text: str, metadata: dict) -> None:
        pass

    async def search(self, query: str, limit: int = 5) -> list[dict]:
        return []

    async def ready(self) -> bool:
        return True


class QdrantEpisodicStore(EpisodicStoreBase):
    """Stores run summaries in Qdrant for payload-based text retrieval.

    Semantic (dense-vector) search requires callers to pass pre-computed
    embeddings via the optional ``vector`` param in ``upsert``.  Without
    vectors the store falls back to exact payload-field matching in ``search``.
    """

    def __init__(self, qdrant_url: str) -> None:
        self._url = qdrant_url
        self._client = None

    async def _get_client(self):
        if self._client is None:
            from qdrant_client import AsyncQdrantClient
            from qdrant_client.models import Distance, VectorParams
            self._client = AsyncQdrantClient(url=self._url)
            collections = await self._client.get_collections()
            names = [c.name for c in collections.collections]
            if _COLLECTION not in names:
                await self._client.create_collection(
                    collection_name=_COLLECTION,
                    vectors_config=VectorParams(size=_VECTOR_SIZE, distance=Distance.COSINE),
                )
        return self._client

    async def upsert(self, run_id: str, text: str, metadata: dict,
                     vector: list[float] | None = None) -> None:
        client = await self._get_client()
        from qdrant_client.models import PointStruct
        vec = vector or [0.0] * _VECTOR_SIZE
        point = PointStruct(
            id=str(uuid.uuid5(uuid.NAMESPACE_DNS, run_id)),
            vector=vec,
            payload={"run_id": run_id, "text": text, **metadata},
        )
        await client.upsert(collection_name=_COLLECTION, points=[point])
        logger.info("episodic_upserted", run_id=run_id)

    async def search(self, query: str, limit: int = 5) -> list[dict]:
        client = await self._get_client()
        from qdrant_client.models import FieldCondition, Filter, MatchText
        results = await client.scroll(
            collection_name=_COLLECTION,
            scroll_filter=Filter(must=[FieldCondition(key="text", match=MatchText(text=query))]),
            limit=limit,
            with_payload=True,
        )
        return [p.payload for p in results[0]]

    async def ready(self) -> bool:
        try:
            await self._get_client()
            return True
        except Exception:  # noqa: BLE001
            return False
