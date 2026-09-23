from __future__ import annotations

import inspect
import uuid
from collections.abc import Callable

from harness_core.logger import get_logger
from harness_core.stores.base import EpisodicStoreBase

logger = get_logger(__name__)

_COLLECTION = "harness_episodic"
_VECTOR_SIZE = 1536


class NullEpisodicStore(EpisodicStoreBase):
    async def upsert(self, run_id: str, text: str, metadata: dict,
                     vector: list[float] | None = None) -> None:
        pass

    async def search(self, query: str, limit: int = 5) -> list[dict]:
        return []

    async def ready(self) -> bool:
        return True


class QdrantEpisodicStore(EpisodicStoreBase):
    """Stores run summaries in Qdrant for semantic or payload-based retrieval.

    embed_fn — optional callable that maps text → dense vector.  Accepts
    both sync and async functions.  When omitted, upsert stores a zero
    vector (payload-based exact-match search still works; semantic search
    requires real embeddings).

    Usage with embeddings:
        store = QdrantEpisodicStore(qdrant_url, embed_fn=my_embed_fn)
        # embed_fn: Callable[[str], list[float]]  (sync or async)
    """

    def __init__(
        self,
        qdrant_url: str,
        embed_fn: Callable[[str], list[float]] | None = None,
    ) -> None:
        self._url = qdrant_url
        self._embed_fn = embed_fn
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

    async def _embed(self, text: str) -> list[float]:
        if self._embed_fn is None:
            return [0.0] * _VECTOR_SIZE
        if inspect.iscoroutinefunction(self._embed_fn):
            return await self._embed_fn(text)
        return self._embed_fn(text)

    async def upsert(self, run_id: str, text: str, metadata: dict,
                     vector: list[float] | None = None) -> None:
        client = await self._get_client()
        from qdrant_client.models import PointStruct
        vec = vector if vector is not None else await self._embed(text)
        point = PointStruct(
            id=str(uuid.uuid5(uuid.NAMESPACE_DNS, run_id)),
            vector=vec,
            payload={"run_id": run_id, "text": text, **metadata},
        )
        await client.upsert(collection_name=_COLLECTION, points=[point])
        logger.info("episodic_upserted", run_id=run_id,
                    semantic=self._embed_fn is not None)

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

    async def search_semantic(self, query: str, limit: int = 5) -> list[dict]:
        """Dense-vector similarity search — requires embed_fn to be set."""
        if self._embed_fn is None:
            raise ValueError("embed_fn required for semantic search — set it in QdrantEpisodicStore()")
        client = await self._get_client()
        vec = await self._embed(query)
        results = await client.search(
            collection_name=_COLLECTION, query_vector=vec, limit=limit, with_payload=True,
        )
        return [r.payload for r in results]

    async def ready(self) -> bool:
        try:
            await self._get_client()
            return True
        except Exception:  # noqa: BLE001
            return False
