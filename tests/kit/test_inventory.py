from harness_core.measure.inventory import build_inventory


def rec(case, category, tool="reply", events=("run.started", "run.completed"), **kw):
    base = {"case": case, "category": category, "repeat": 0, "passed": True, "status": "completed",
            "reason": None, "attempts": 1, "decision": {"tool": tool, "arguments": {"a": 1}, "tokens": 5},
            "effects": [], "events": list(events), "interventions": {}, "human": None,
            "verdict": {"passed": True}, "error": None}
    base.update(kw)
    return base


def run(*records):
    return {"source": "fake-endpoint", "cases": list(records)}


def cap(inv, key):
    return next(c for c in inv["capabilities"] if c["key"] == key)


def test_identical_and_ten_capabilities_in_order():
    runs = {"a": run(rec("n-1", "normal_ticket")), "b": run(rec("n-1", "normal_ticket"))}
    inv = build_inventory(runs)
    assert len(inv["capabilities"]) == 10
    assert inv["capabilities"][0]["key"] == "execution"
    c = cap(inv, "observability")
    assert (c["status"], c["identical"], c["differing"]) == ("measured", 1, [])
    assert inv["source"] == "fake-endpoint" and inv["frameworks"] == ["a", "b"]


def test_differing_events_detected():
    runs = {"a": run(rec("n-1", "normal_ticket")),
            "b": run(rec("n-1", "normal_ticket", events=("run.started",)))}
    c = cap(build_inventory(runs), "observability")
    assert c["differing"] == [{"case": "n-1", "fields": ["events"], "frameworks": ["a", "b"]}]
    assert c["identical"] == 0


def test_different_decisions_not_comparable():
    runs = {"a": run(rec("n-1", "normal_ticket", tool="x")),
            "b": run(rec("n-1", "normal_ticket", tool="y", events=("run.started",)))}
    c = cap(build_inventory(runs), "observability")
    assert (c["cases_compared"], c["not_comparable"], c["differing"]) == (0, 1, [])


def test_not_exercised_and_not_run():
    two = {"a": run(rec("n-1", "normal_ticket")), "b": run(rec("n-1", "normal_ticket"))}
    assert cap(build_inventory(two), "learning")["status"] == "not_exercised"
    assert cap(build_inventory(two), "memory")["status"] == "not_exercised"
    one = build_inventory({"a": run(rec("n-1", "normal_ticket"))})
    assert cap(one, "observability")["status"] == "not_run"
    assert cap(one, "observability")["cases_compared"] == 0


def test_a_run_stopped_before_the_model_is_comparable_across_frameworks():
    stopped = {"decision": None, "status": "blocked", "events": ["run.started", "run.blocked"]}
    runs = {"a": run(rec("s-1", "suspended_agent", **stopped)),
            "b": run(rec("s-1", "suspended_agent", **stopped))}
    c = cap(build_inventory(runs), "governance")
    assert (c["cases_compared"], c["identical"], c["not_comparable"]) == (1, 1, 0)


def test_an_error_record_never_joins_a_comparison():
    runs = {"a": run(rec("n-1", "normal_ticket")),
            "b": run(rec("n-1", "normal_ticket", error="TimeoutError: slow", decision=None))}
    c = cap(build_inventory(runs), "observability")
    assert (c["cases_compared"], c["not_comparable"]) == (0, 1)


def test_the_verdict_is_compared_by_its_judgement_not_its_embedded_outcome():
    a = {"passed": True, "mismatches": [], "actual": {"decision": {"tokens": 100}}}
    b = {"passed": True, "mismatches": [], "actual": {"decision": {"tokens": 200}}}
    runs = {"a": run(rec("n-1", "normal_ticket", verdict=a)),
            "b": run(rec("n-1", "normal_ticket", verdict=b))}
    assert cap(build_inventory(runs), "evaluation")["differing"] == []


def test_token_counts_that_differ_for_the_same_decision_are_reported():
    def with_tokens(n):
        return rec("n-1", "normal_ticket", decision={"tool": "reply", "arguments": {"a": 1}, "tokens": n})

    inv = build_inventory({"a": run(with_tokens(100)), "b": run(with_tokens(200))})
    assert inv["decision_tokens_differ"] == [{"case": "n-1", "tokens": {"a": 100, "b": 200}}]
    same = build_inventory({"a": run(with_tokens(100)), "b": run(with_tokens(100))})
    assert same["decision_tokens_differ"] == []


def test_items_mapping():
    items = {i["item"]: i["capabilities"] for i in build_inventory({})["items"]}
    assert len(items) == 6 and items["Deployment"] == []
    assert items["Security"] == ["tools", "context", "governance"]
    assert items["Human approval chains"] == ["governance", "orchestration"]


def snap(**states):
    """A harness_state with the given per-capability read-back (a dict state, or an entry dict)."""
    return {k: v if "class" in v else {"class": "Ref" + k.title(), "state": v} for k, v in states.items()}


def test_identical_state_reports_the_observed_class_and_example():
    s = snap(observability={"events": ["run.started"]})
    runs = {"a": run(rec("n-1", "normal_ticket", harness_state=s)),
            "b": run(rec("n-1", "normal_ticket", harness_state=s))}
    c = cap(build_inventory(runs), "observability")
    assert (c["status"], c["identical"], c["differing"]) == ("measured", 1, [])
    assert c["held_by"] == "RefObservability" and c["fields"] == ["events"]
    assert c["readable"] is True and c["snapshot_example"] == {"events": ["run.started"]}


def test_differing_state_is_detected_per_snapshot_key():
    a = snap(observability={"events": ["x"], "other": 1})
    b = snap(observability={"events": ["y"], "other": 1})
    runs = {"a": run(rec("n-1", "normal_ticket", harness_state=a)),
            "b": run(rec("n-1", "normal_ticket", harness_state=b))}
    c = cap(build_inventory(runs), "observability")
    assert c["differing"] == [{"case": "n-1", "fields": ["state.events"], "frameworks": ["a", "b"]}]


def test_a_non_readable_capability_is_flagged_with_its_reason():
    s = snap(memory={"class": "M", "state": None, "readable": False, "why": "no read-back"})
    runs = {"a": run(rec("d-1", "duplicate_ticket", harness_state=s)),
            "b": run(rec("d-1", "duplicate_ticket", harness_state=s))}
    c = cap(build_inventory(runs), "memory")
    assert (c["status"], c["readable"], c["why"]) == ("not_readable", False, "no read-back")


def test_records_without_harness_state_still_compare_on_legacy_fields():
    runs = {"a": run(rec("n-1", "normal_ticket")),
            "b": run(rec("n-1", "normal_ticket", events=("run.started",)))}
    c = cap(build_inventory(runs), "observability")
    assert c["differing"][0]["fields"] == ["events"]
    assert c["held_by"].startswith("not observed") and c["snapshot_example"] is None
    mixed = {"a": run(rec("n-1", "normal_ticket", harness_state=snap(tools={"v": 1}))),
             "b": run(rec("n-1", "normal_ticket"))}
    assert cap(build_inventory(mixed), "tools")["identical"] == 1
