import threading
import time
from importlib import metadata

import pytest

from harness_core.kernel.memory import (
    MEMORY,
    LocalMemoryPlugin,
    MemoryFiles,
    PluginRegistry,
    SessionStore,
)


class Fixed:
    def __init__(self, name, items):
        self.name, self.items, self.remembered = name, items, []

    def recall(self, query, limit):
        return list(self.items)

    def remember(self, text, tags=()):
        self.remembered.append((text, tags))


class Boom(Fixed):
    def recall(self, query, limit):
        raise RuntimeError("do-not-log-this-detail")

    def remember(self, text, tags=()):
        raise RuntimeError("nope")


class Hang(Fixed):
    release = threading.Event()

    def recall(self, query, limit):
        self.release.wait(30)
        return ["late"]


class WrongType(Fixed):
    def recall(self, query, limit):
        return "a string, not a list"


class MixedList(Fixed):
    def recall(self, query, limit):
        return ["ok", 3]


@pytest.fixture(autouse=True)
def _release():
    yield
    Hang.release.set()
    Hang.release = threading.Event()


def test_merge_round_robin_dedupes_and_limits():
    reg = PluginRegistry(timeout=2)
    reg.register(Fixed("a", ["a1", "shared", "a3"]))
    reg.register(Fixed("b", ["b1", "shared", "b3"]))
    assert reg.recall_all("q", 10) == ["a1", "b1", "shared", "a3", "b3"]
    assert reg.recall_all("q", 3) == ["a1", "b1", "shared"]


def test_bad_plugins_are_isolated_and_logged_by_name_and_type(capsys):
    reg = PluginRegistry(timeout=0.3)
    for p in (Boom("boom", []), Hang("hang", []), WrongType("wrong", []), MixedList("mixed", [])):
        reg.register(p)
    reg.register(Fixed("good", ["fine"]))
    start = time.monotonic()
    assert reg.recall_all("q") == ["fine"]
    assert time.monotonic() - start < 3
    out = capsys.readouterr()
    text = out.out + out.err
    for expected in ("boom", "hang", "wrong", "mixed", "RuntimeError", "WrongType"):
        assert expected in text
    assert "do-not-log-this-detail" not in text


def test_remember_all_isolates_failures():
    good = Fixed("good", [])
    reg = PluginRegistry(timeout=1)
    reg.register(Boom("boom", []))
    reg.register(good)
    assert reg.remember_all("note", ("t",)) == ["good"]
    assert good.remembered == [("note", ("t",))]


def test_register_validates_and_rejects_duplicates():
    reg = PluginRegistry()
    with pytest.raises(TypeError):
        reg.register(object())
    reg.register(Fixed("a", []))
    with pytest.raises(ValueError, match="duplicate"):
        reg.register(Fixed("a", []))


def test_timeout_comes_from_env_and_bad_value_is_loud(monkeypatch):
    monkeypatch.setenv("HARNESS_MEMORY_PLUGIN_TIMEOUT", "1.5")
    assert PluginRegistry().timeout == 1.5
    monkeypatch.setenv("HARNESS_MEMORY_PLUGIN_TIMEOUT", "soon")
    with pytest.raises(ValueError, match="HARNESS_MEMORY_PLUGIN_TIMEOUT"):
        PluginRegistry()
    monkeypatch.delenv("HARNESS_MEMORY_PLUGIN_TIMEOUT")
    assert PluginRegistry().timeout == 5.0


class FakeEntryPoint:
    def __init__(self, name, target):
        self.name, self._target = name, target

    def load(self):
        if isinstance(self._target, Exception):
            raise self._target
        return self._target


def test_discover_uses_entry_points_and_skips_broken_ones(monkeypatch):
    seen = {}

    def fake_entry_points(**kw):
        seen.update(kw)
        return [
            FakeEntryPoint("cls", lambda: Fixed("from-factory", ["x"])),
            FakeEntryPoint("inst", Fixed("from-instance", ["y"])),
            FakeEntryPoint("broken", ImportError("missing dependency")),
            FakeEntryPoint("junk", 42),
        ]

    monkeypatch.setattr(metadata, "entry_points", fake_entry_points)
    reg = PluginRegistry(timeout=1)
    assert reg.discover() == ["from-factory", "from-instance"]
    assert seen == {"group": "harness_core.memory"}
    assert reg.recall_all("q") == ["x", "y"]
    reg.discover(group="other.group")
    assert seen == {"group": "other.group"}


def test_reference_plugin_over_files_and_history(tmp_path):
    files = MemoryFiles(tmp_path / "m")
    store = SessionStore(tmp_path / "h.sqlite")
    reg = PluginRegistry(timeout=2)
    reg.register(LocalMemoryPlugin(files, store))
    store.record("s1", "user", "the staging cluster is called orca")
    reg.remember_all("deploys go through canary first", ("ops", "bad tag!"))
    assert files.entries(MEMORY)[0].text == "[ops][badtag] deploys go through canary first"
    found = reg.recall_all("canary orca")
    assert any("canary" in f for f in found) and any("orca" in f for f in found)
    files.append("USER.md", "canary is my nickname")
    assert not any("nickname" in f for f in reg.recall_all("nickname"))
    store.close()
