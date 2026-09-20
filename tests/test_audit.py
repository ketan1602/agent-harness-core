import pytest

from harness_core.audit import AuditEmitter


@pytest.fixture
def emitter():
    return AuditEmitter("run-123", "test-agent", "1.0.0")


def test_all_emit_methods_produce_events(emitter):
    emitter.emit_run_start("abc123", "InputSchema")
    emitter.emit_node_entry("node1", "hash1")
    emitter.emit_node_exit("node1", "hash2", 100)
    emitter.emit_decision("node1", "route", "left", "reason")
    emitter.emit_run_complete("out_hash", True, 0.001)
    assert len(emitter.events()) == 5


def test_events_contain_run_id(emitter):
    emitter.emit_run_start("abc", "Schema")
    assert emitter.events()[0]["run_id"] == "run-123"


def test_events_contain_timestamp(emitter):
    emitter.emit_run_start("abc", "Schema")
    assert "timestamp" in emitter.events()[0]


def test_hash_is_deterministic():
    h1 = AuditEmitter.hash({"key": "value"})
    h2 = AuditEmitter.hash({"key": "value"})
    assert h1 == h2


def test_hash_is_16_chars():
    h = AuditEmitter.hash({"key": "value"})
    assert len(h) == 16
