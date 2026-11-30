from harness_core.kernel.contracts import TraceEvent
from harness_core.kernel.trace import InMemoryTelemetry


def test_collects_events_and_sums_counters():
    tel = InMemoryTelemetry()
    tel.emit(TraceEvent(run_id="r", seq=0, ts=1.0, kind="k"))
    tel.count("c")
    tel.count("c", 2, label="x")
    assert [e.kind for e in tel.events] == ["k"] and tel.counters["c"] == 3
