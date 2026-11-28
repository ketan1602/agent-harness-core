"""Redaction and the content guard."""

import pytest

from harness_core.engine.errors import ContentRejected
from harness_core.engine.redaction import MASK, assert_content_free, redact


def test_redact_masks_keys_and_bearer_tokens():
    assert redact("a sk-LEAKYSECRET99 b Bearer abc.def.ghi") == f"a {MASK} b {MASK}"
    assert redact(None) is None and redact("plain text") == "plain text"


@pytest.mark.parametrize(
    "bad",
    [
        {"prompt": "x"},
        {"a": {"b": [{"Messages": []}]}},
        {"note": "Bearer abc.def"},
        {"list": ["fine", "sk-ABCDEFGH12"]},
    ],
)
def test_guard_rejects_content_like_fields_at_any_depth(bad):
    with pytest.raises(ContentRejected):
        assert_content_free(bad)


def test_guard_accepts_structural_events():
    assert_content_free(
        {
            "type": "run_state",
            "run_id": "r",
            "to": "queued",
            "reason": "",
            "from": None,
            "epoch": 1,
            "at": 1.0,
        }
    )


def test_relay_parks_content_like_row_without_sending():
    from harness_core.engine.engine.outbox import Relay
    from harness_core.engine.testkit import (
        CrashInjector,
        FakeAudit,
        FakeClock,
        InMemoryMetrics,
        InMemoryStore,
    )

    store, audit = InMemoryStore(), FakeAudit()
    oid = store.outbox_add({"to": "ok"})
    store.outbox[oid]["prompt"] = "smuggled past the store"  # simulates a trigger-written row
    Relay(store, FakeClock(), audit, InMemoryMetrics(), CrashInjector()).tick()
    assert audit.events == [] and store._rows[oid]["dead"]
    assert len(store.outbox_pending()) == 1  # still visible as undelivered
