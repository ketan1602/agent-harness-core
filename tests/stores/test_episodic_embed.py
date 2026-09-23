"""QdrantEpisodicStore — embed_fn injection and fallback behaviour."""
from harness_core.stores.episodic import NullEpisodicStore, QdrantEpisodicStore


async def test_null_store_upsert_accepts_vector_param():
    store = NullEpisodicStore()
    await store.upsert("run-1", "text", {}, vector=[0.1] * 10)


def test_qdrant_store_stores_embed_fn():
    def my_embed(text: str) -> list[float]:
        return [0.5] * 1536

    store = QdrantEpisodicStore("http://localhost:6333", embed_fn=my_embed)
    assert store._embed_fn is my_embed


def test_qdrant_store_without_embed_fn_uses_none():
    store = QdrantEpisodicStore("http://localhost:6333")
    assert store._embed_fn is None


async def test_embed_helper_returns_zero_vector_when_no_fn():
    store = QdrantEpisodicStore("http://localhost:6333")
    vec = await store._embed("some text")
    assert vec == [0.0] * 1536


async def test_embed_helper_calls_sync_fn():
    calls = []

    def my_embed(text: str) -> list[float]:
        calls.append(text)
        return [0.1] * 1536

    store = QdrantEpisodicStore("http://localhost:6333", embed_fn=my_embed)
    vec = await store._embed("hello")
    assert calls == ["hello"]
    assert len(vec) == 1536


async def test_embed_helper_calls_async_fn():
    calls = []

    async def my_embed(text: str) -> list[float]:
        calls.append(text)
        return [0.2] * 1536

    store = QdrantEpisodicStore("http://localhost:6333", embed_fn=my_embed)
    vec = await store._embed("world")
    assert calls == ["world"]
    assert len(vec) == 1536


async def test_search_semantic_raises_without_embed_fn():
    import pytest
    store = QdrantEpisodicStore("http://localhost:6333")
    with pytest.raises(ValueError, match="embed_fn required"):
        await store.search_semantic("query")
