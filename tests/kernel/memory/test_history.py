import pytest

from harness_core.kernel.memory import SessionStore, fts_query

FAKE_KEY = "sk-" + "A1b2C3d4E5f6G7h8"


@pytest.fixture
def store(tmp_path):
    tick = iter(range(1000, 2000))
    s = SessionStore(tmp_path / "db" / "history.sqlite", clock=lambda: float(next(tick)))
    yield s
    s.close()


def test_search_ranks_by_bm25_and_bounds_snippets(store):
    store.record("s1", "user", "the deploy failed once")
    store.record("s1", "assistant", "deploy deploy deploy failure analysis of the deploy")
    store.record("s2", "user", "x " * 3000 + "deploy at the very end")
    hits = store.search("deploy")
    assert len(hits) == 3
    assert hits[0].role == "assistant" and hits[0].score >= hits[1].score >= hits[2].score
    assert all(len(h.snippet) <= 240 for h in hits)
    assert "[deploy]" in hits[0].snippet


def test_limit_and_session_scope(store):
    for i in range(5):
        store.record("s1", "user", f"alpha note {i}")
    store.record("s2", "user", "alpha elsewhere")
    assert len(store.search("alpha", limit=2)) == 2
    assert {h.session_id for h in store.search("alpha", session_id="s2")} == {"s2"}
    assert len(store.search("alpha", limit=10_000)) == 6


@pytest.mark.parametrize(
    "query",
    [
        '"; DROP TABLE messages; --',
        "alpha AND OR NOT (",
        '"unbalanced',
        "text:alpha",
        "alpha NEAR/2 beta",
        "* ^alpha -beta",
        "alpha' OR '1'='1",
        "",
        "   ",
        "\x00\n\t",
        "a" * 100_000,
        "())(( ** \"\" ''",
    ],
)
def test_hostile_queries_never_raise_or_touch_the_data(store, query):
    store.record("s1", "user", "alpha beta gamma")
    store.search(query)
    assert len(store.search("alpha")) == 1
    assert store.sessions()[0].messages == 1


def test_operators_are_plain_words(store):
    store.record("s1", "user", "cats and dogs")
    assert fts_query("cats AND dogs") == '"cats" OR "AND" OR "dogs"'
    assert len(store.search("NOT cats")) == 1


def test_text_is_scrubbed_before_storage(store, tmp_path):
    store.record("s1", "user", f"my key is {FAKE_KEY} thanks")
    assert store.search(FAKE_KEY) == []
    assert "[REDACTED]" in store.search("thanks")[0].snippet
    raw = (tmp_path / "db" / "history.sqlite").read_bytes()
    assert FAKE_KEY.encode() not in raw


def test_sessions_and_purge(store):
    store.record("old", "user", "ancient history")  # ts 1000
    store.record("new", "user", "recent history")  # ts 1001
    store.record("new", "assistant", "more history")  # ts 1002
    info = {s.session_id: s for s in store.sessions()}
    assert info["new"].messages == 2 and info["old"].first_ts == 1000.0
    assert store.sessions()[0].session_id == "new"
    assert store.purge_before(1001.0) == 1
    assert store.search("ancient") == [] and len(store.search("history")) == 2


@pytest.mark.parametrize(
    "sid,role", [("", "user"), ("a b", "user"), ("s", "Bad Role"), ("../x", "u")]
)
def test_invalid_ids_rejected(store, sid, role):
    with pytest.raises(ValueError):
        store.record(sid, role, "x")


def test_blank_text_is_not_indexed(store):
    assert store.record("s", "user", "  \n") is None and store.sessions() == []
