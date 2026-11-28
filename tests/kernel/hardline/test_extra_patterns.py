"""HARNESS_HARDLINE_EXTRA: additions only; a malformed file is a loud error naming the variable."""

import json

import pytest

from harness_core.kernel.loop.executor import ToolExecutor
from harness_core.kernel.loop.tracer import Tracer
from harness_core.kernel.policy import Hardline, HardlineConfigError, TierPolicy
from harness_core.kernel.trace import InMemoryTelemetry

from .helpers import SHELL, SQL, Probe, Registry, named, shell, sql

ENV = "HARNESS_HARDLINE_EXTRA"


def write(tmp_path, monkeypatch, data, raw=None):
    path = tmp_path / "extra.json"
    path.write_text(raw if raw is not None else json.dumps(data), encoding="utf-8")
    monkeypatch.setenv(ENV, str(path))
    return path


def test_no_default_path(monkeypatch):
    monkeypatch.delenv(ENV, raising=False)
    assert Hardline().check(shell("curl", "x"), SHELL) is None


def test_extra_rules_add_on_every_surface(tmp_path, monkeypatch):
    write(
        tmp_path,
        monkeypatch,
        [
            {"surface": "shell", "id": "no-curl", "regex": "^curl\\b", "category": "network"},
            {"surface": "sql", "id": "no-vacuum", "regex": "^VACUUM"},
            {"surface": "tool_name", "id": "no-purge", "regex": "^purge_all$"},
        ],
    )
    guard = Hardline()
    hit = guard.check(shell("curl", "https://example.test"), SHELL)
    assert (hit.rule_id, hit.category) == ("extra.no-curl", "network")
    assert guard.check(sql("vacuum full"), SQL).rule_id == "extra.no-vacuum"
    assert guard.check(named("purge_all"), Probe("purge_all")).rule_id == "extra.no-purge"
    assert guard.check(shell("ls"), SHELL) is None


def test_extra_view_can_be_chosen(tmp_path, monkeypatch):
    write(
        tmp_path, monkeypatch, [{"surface": "shell", "id": "raw", "regex": "SECRET", "view": "raw"}]
    )
    assert Hardline().check(shell("echo", "secret"), SHELL).rule_id == "extra.raw"


@pytest.mark.parametrize("data", [[], [{"surface": "shell", "id": "x", "regex": "^nothing$"}]])
def test_extra_rules_cannot_remove_or_weaken_a_builtin(tmp_path, monkeypatch, data):
    write(tmp_path, monkeypatch, data)
    guard = Hardline()
    assert guard.check(shell("rm", "-rf", "/"), SHELL).rule_id == "shell.rm_recursive_root"
    assert guard.check(sql("DROP DATABASE x"), SQL).rule_id == "sql.drop_database"
    assert guard.check(named("delete_database"), None).rule_id == "tool.delete_database"


def test_extra_id_cannot_shadow_a_builtin_id(tmp_path, monkeypatch):
    write(tmp_path, monkeypatch, [{"surface": "shell", "id": "shell.mkfs", "regex": "^zzz$"}])
    guard = Hardline()
    assert guard.check(shell("mkfs", "x"), SHELL).rule_id == "shell.mkfs"
    assert guard.check(shell("zzz"), SHELL).rule_id == "extra.shell.mkfs"


BAD = [
    ("{not json", None),
    (None, {"surface": "shell"}),
    (None, [{"surface": "shell", "id": "x"}]),
    (None, [{"surface": "ruby", "id": "x", "regex": "x"}]),
    (None, [{"surface": "shell", "id": "x", "regex": "("}]),
    (None, [{"surface": "shell", "id": "Bad Id!", "regex": "x"}]),
    (None, [{"surface": "shell", "id": "x", "regex": "x", "view": "nope"}]),
    (None, [{"surface": "shell", "id": 5, "regex": "x"}]),
    (None, ["not an object"]),
]


@pytest.mark.parametrize(("raw", "data"), BAD)
def test_malformed_file_is_loud_and_names_the_variable_only(tmp_path, monkeypatch, raw, data):
    path = write(tmp_path, monkeypatch, data, raw)
    with pytest.raises(HardlineConfigError) as exc:
        Hardline()
    assert ENV in str(exc.value) and str(path) not in str(exc.value)


def test_missing_file_is_loud(tmp_path, monkeypatch):
    monkeypatch.setenv(ENV, str(tmp_path / "absent.json"))
    with pytest.raises(HardlineConfigError, match=ENV):
        Hardline()


def test_executor_and_policy_fail_at_construction(tmp_path, monkeypatch):
    write(tmp_path, monkeypatch, None, "{broken")
    with pytest.raises(HardlineConfigError, match=ENV):
        TierPolicy(allow=["shell"])
    with pytest.raises(HardlineConfigError, match=ENV):
        ToolExecutor(
            Registry(), TierPolicy.__new__(TierPolicy), Tracer(InMemoryTelemetry(), "r", float)
        )
