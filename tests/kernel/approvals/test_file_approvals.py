import pytest

from harness_core.kernel.approvals import ApprovalRefused, FileApprovals
from harness_core.kernel.contracts import ToolCall

CALL = ToolCall(id="c1", name="drop", arguments={"t": "a"})


def test_state_survives_a_new_instance_over_the_same_directory(tmp_path):
    first = FileApprovals(tmp_path)
    req = first.request("run1", CALL, "agent")
    first.decide(req.id, "alice", True)
    second = FileApprovals(tmp_path)
    assert second.status(req.id).status == "granted" and second.status(req.id).approver == "alice"
    assert second.consume(req.id, CALL) is True
    assert FileApprovals(tmp_path).consume(req.id, CALL) is False  # consumed state is durable


def test_self_approval_still_refused_after_restart(tmp_path):
    req = FileApprovals(tmp_path).request("run1", CALL, "agent")
    with pytest.raises(ApprovalRefused):
        FileApprovals(tmp_path).decide(req.id, "agent", True)


def test_ids_do_not_collide_across_instances(tmp_path):
    a, b = FileApprovals(tmp_path), FileApprovals(tmp_path)
    assert a.request("r", CALL, "x").id != b.request("r", CALL, "x").id


def test_unknown_request_is_keyerror(tmp_path):
    with pytest.raises(KeyError):
        FileApprovals(tmp_path).status("missing")


@pytest.mark.parametrize("bad", ["../escape", "a/../b", "", ".hidden/..", "x y"])
def test_request_ids_cannot_escape_the_root(tmp_path, bad):
    ap = FileApprovals(tmp_path / "ap")
    with pytest.raises((ValueError, KeyError)):
        ap.status(bad)
