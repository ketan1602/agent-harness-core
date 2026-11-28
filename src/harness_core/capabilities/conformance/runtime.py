"""Checks for Knowledge, Context, Memory and Orchestration."""
from __future__ import annotations

from harness_core.capabilities.conformance.helpers import Clock
from harness_core.capabilities.conformance.kit import check

RECORDS = [
    {"scope": "a", "source_id": "doc-1", "text": "refund policy for orders"},
    {"scope": "b", "source_id": "doc-2", "text": "refund policy for orders"},
]


@check("knowledge")
async def check_retrieval_is_scoped(make):
    hits = await make(RECORDS).retrieve("refund", "a")
    assert [h["source_id"] for h in hits] == ["doc-1"]


@check("knowledge")
async def check_hits_carry_provenance(make):
    (hit,) = await make(RECORDS).retrieve("refund", "b")
    assert hit["source_id"] == "doc-2"


@check("knowledge")
async def check_no_match_returns_nothing(make):
    assert await make(RECORDS).retrieve("unrelated", "a") == []


@check("context")
async def check_fields_outside_the_allow_list_are_dropped(make):
    out = await make({"id"}).assemble({"id": 1, "secret": 2}, [], [])
    assert out["request"] == {"id": 1}


@check("context")
async def check_knowledge_and_memories_are_included(make):
    out = await make({"id"}).assemble({"id": 1}, [{"k": 1}], [{"m": 1}])
    assert out["knowledge"] == [{"k": 1}] and out["memories"] == [{"m": 1}]


@check("context")
async def check_empty_request_is_fine(make):
    assert (await make({"id"}).assemble({}, [], []))["request"] == {}


@check("context")
async def check_budget_drops_memories_before_knowledge(make):
    out = await make({"id"}, token_budget=5).assemble(
        {"id": 1}, [{"fact": "one two three"}], [{"m": "x"}])
    assert len(out["knowledge"]) == 1 and out["memories"] == []
    assert out["dropped"] == {"knowledge": 0, "memories": 1}


@check("context")
async def check_everything_is_kept_when_it_fits(make):
    out = await make({"id"}, token_budget=100).assemble({"id": 1}, [{"k": 1}], [{"m": 1}])
    assert out["dropped"] == {"knowledge": 0, "memories": 0}


@check("context")
async def check_request_is_never_dropped_by_the_budget(make):
    out = await make({"id"}, token_budget=0).assemble({"id": 1}, [{"k": 1}], [])
    assert out["request"] == {"id": 1} and out["knowledge"] == []


@check("context")
async def check_lower_priority_never_displaces_higher(make):
    out = await make({"id"}, token_budget=3).assemble(
        {"id": 1}, [{"fact": "one two three"}], [{"m": "x"}])
    assert out["knowledge"] == [] and out["memories"] == []


@check("memory")
async def check_recall_is_scoped(make):
    memory = make()
    await memory.remember({"fact": "gold"}, "a")
    await memory.remember({"fact": "gold"}, "b")
    assert len(await memory.recall("gold", "a")) == 1


@check("memory")
async def check_remember_returns_an_id_and_can_be_recalled(make):
    memory = make()
    item_id = await memory.remember({"fact": "silver"}, "a")
    assert item_id and (await memory.recall("silver", "a"))[0]["id"] == item_id


@check("memory")
async def check_unrelated_query_recalls_nothing(make):
    memory = make()
    await memory.remember({"fact": "silver"}, "a")
    assert await memory.recall("bronze", "a") == []


@check("memory")
async def check_expired_items_are_forgotten(make):
    clock = Clock()
    memory = make(ttl_seconds=100, clock=clock)
    await memory.remember({"fact": "gold"}, "a")
    clock.now = 99
    assert len(await memory.recall("gold", "a")) == 1
    clock.now = 101
    assert await memory.recall("gold", "a") == []


@check("memory")
async def check_overflow_folds_the_oldest_into_a_summary(make):
    memory = make(max_items=2)
    for fact in ("alpha", "beta", "gamma"):
        await memory.remember({"fact": fact}, "a")
    folded = await memory.recall("alpha", "a")
    assert len(folded) == 1 and folded[0]["consolidated"] is True
    assert len(await memory.recall("beta", "a")) == 1
    assert len(await memory.recall("gamma", "a")) == 1


@check("memory")
async def check_summaries_outlive_the_ttl(make):
    clock = Clock()
    memory = make(ttl_seconds=10, max_items=1, clock=clock)
    await memory.remember({"fact": "alpha"}, "a")
    await memory.remember({"fact": "beta"}, "a")
    clock.now = 1000
    assert await memory.recall("beta", "a") == []
    assert len(await memory.recall("alpha", "a")) == 1


@check("memory")
async def check_consolidation_is_per_scope(make):
    memory = make(max_items=1)
    await memory.remember({"fact": "alpha"}, "a")
    await memory.remember({"fact": "beta"}, "b")
    assert len(await memory.recall("alpha", "a")) == 1
    assert await memory.recall("alpha", "b") == []
    assert not any(m.get("consolidated") for m in await memory.recall("beta", "b"))


@check("orchestration")
async def check_routes_by_rule(make):
    orchestration = make(lambda r: r.get("amount", 0) > 100)
    assert await orchestration.route({"amount": 500}) == "approval"
    assert await orchestration.route({"amount": 5}) == "default"


@check("orchestration")
async def check_checkpoint_round_trips_and_is_copied(make):
    orchestration = make(lambda r: False)
    state = {"step": 2}
    await orchestration.checkpoint("r1", state)
    state["step"] = 99
    assert await orchestration.load_checkpoint("r1") == {"step": 2}


@check("orchestration")
async def check_unknown_checkpoint_is_none(make):
    assert await make(lambda r: False).load_checkpoint("missing") is None
