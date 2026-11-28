import pytest

from harness_core.kernel.evals import Reply, parse
from harness_core.kernel.evals.checks import failures
from harness_core.kernel.state import WorkspaceState, capture, snapshot


def case(expect):
    doc = {"name": "demo", "cases": [{"id": "c1", "prompt": "hi", "expect": expect}]}
    return parse(doc).cases[0]


def test_tool_order_is_a_subsequence_check():
    c = case({"tool_order": ["read_file", "edit_file"]})
    assert failures(c, Reply(tool_calls=("grep", "read_file", "shell", "edit_file"))) == []
    assert failures(c, Reply(tool_calls=("edit_file", "read_file")))
    assert failures(c, Reply())


def test_tool_args_matches_any_call_with_those_values():
    c = case({"tool_args": {"edit_file": {"path": "a.py"}}})
    calls = (("edit_file", {"path": "b.py"}), ("edit_file", {"path": "a.py", "old_string": "x"}))
    assert failures(c, Reply(calls=calls)) == []
    assert failures(c, Reply(calls=(("edit_file", {"path": "b.py"}),)))
    assert failures(c, Reply(tool_calls=("edit_file",)))  # names alone carry no arguments


def test_state_keys_graded():
    c = case({"changed_files": ["src/a.py"], "unchanged": ["tests/"], "verify_exit": 0})
    assert failures(c, Reply(state=WorkspaceState(("src/a.py",), 0))) == []
    extra = failures(c, Reply(state=WorkspaceState(("src/a.py", "src/b.py"), 0)))
    assert any("unexpected" in f for f in extra)
    assert any("missing" in f for f in failures(c, Reply(state=WorkspaceState((), 0))))
    bad = failures(c, Reply(state=WorkspaceState(("src/a.py", "tests/t.py"), 1)))
    assert any("must not change" in f for f in bad) and any("verify exit" in f for f in bad)


def test_state_keys_fail_closed_without_state():
    for key, val in (("changed_files", []), ("unchanged", ["x"]), ("verify_exit", 0)):
        assert failures(case({key: val}), Reply()) == ["no workspace state captured"]


def test_empty_changed_files_means_nothing_changes():
    assert failures(case({"changed_files": []}), Reply(state=WorkspaceState((), None))) == []
    assert failures(case({"changed_files": []}), Reply(state=WorkspaceState(("x",), None)))


@pytest.mark.parametrize(
    "expect",
    [
        {"changed_files": "a"},
        {"changed_files": [1]},
        {"unchanged": []},
        {"verify_exit": "0"},
        {"verify_exit": True},
    ],
)
def test_bad_state_values_rejected(expect):
    with pytest.raises(ValueError):
        case(expect)


def test_unknown_key_still_fails_closed():
    with pytest.raises(ValueError, match="unknown expect keys"):
        case({"made_up": 1})


def test_capture_detects_add_modify_delete(tmp_path):
    (tmp_path / "a").write_text("1")
    (tmp_path / "b").write_text("1")
    before = snapshot(tmp_path)
    (tmp_path / "a").write_text("2")
    (tmp_path / "b").unlink()
    (tmp_path / "c").write_text("3")
    assert capture(before, tmp_path, 0) == WorkspaceState(("a", "b", "c"), 0)
