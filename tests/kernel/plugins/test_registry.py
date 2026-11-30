import sys

import pytest

from harness_core.kernel import plugins
from harness_core.kernel.plugins import PluginError, PluginRegistry


class Ep:
    def __init__(self, name, value, loader):
        self.name, self.value, self._loader = name, value, loader

    def load(self):
        return self._loader()


class Good:
    def poll(self):
        return []


def fake_eps(groups):
    return lambda group: groups.get(group, [])


def reg(**groups):
    return PluginRegistry(fake_eps(groups))


def test_unknown_kind_raises_everywhere():
    r = reg()
    for call in (
        lambda: r.names("memory"),
        lambda: r.resolve("nope", "x"),
        lambda: r.register("nope", "x", Good),
    ):
        with pytest.raises(PluginError, match="unknown plugin kind"):
            call()


def test_kinds_are_the_closed_five():
    assert set(plugins.KINDS) == {
        "channel",
        "provider",
        "sandbox",
        "skill_source",
        "trigger_source",
    }


def test_entry_point_discovery_and_resolve():
    r = reg(**{"harness_core.plugins.trigger_source": [Ep("cron", "m:Good", lambda: Good)]})
    assert r.names("trigger_source") == ["cron"]
    assert r.resolve("trigger_source", "cron") is Good


def test_real_distribution_entry_point(tmp_path, monkeypatch):
    dist = tmp_path / "fakeplug-1.0.dist-info"
    dist.mkdir()
    (dist / "METADATA").write_text("Metadata-Version: 2.1\nName: fakeplug\nVersion: 1.0\n")
    (dist / "entry_points.txt").write_text(
        "[harness_core.plugins.trigger_source]\nreal = fakeplug_mod:Good\n"
    )
    (tmp_path / "fakeplug_mod.py").write_text(
        "class Good:\n    def poll(self):\n        return []\n"
    )
    monkeypatch.syspath_prepend(str(tmp_path))
    r = PluginRegistry()
    assert "real" in r.names("trigger_source")
    assert r.resolve("trigger_source", "real").__name__ == "Good"
    sys.modules.pop("fakeplug_mod", None)


def test_missing_name_error_names_kind_and_available():
    with pytest.raises(PluginError, match=r"no sandbox plugin 'zzz'.*docker"):
        reg().resolve("sandbox", "zzz")


def test_lazy_loading_only_requested_plugin_is_imported():
    def boom():
        raise RuntimeError("must not import")

    r = reg(
        **{
            "harness_core.plugins.trigger_source": [
                Ep("ok", "m:Good", lambda: Good),
                Ep("broken", "m:X", boom),
            ]
        }
    )
    assert r.names("trigger_source") == ["broken", "ok"]
    assert r.resolve("trigger_source", "ok") is Good
    with pytest.raises(PluginError, match="failed to load"):
        r.resolve("trigger_source", "broken")


def test_builtins_are_not_imported_until_resolved():
    sys.modules.pop("harness_core.kernel.sandboxes.docker", None)
    r = reg()
    assert "docker" in r.names("sandbox")
    assert "harness_core.kernel.sandboxes.docker" not in sys.modules


def test_duplicate_across_distributions_raises_unless_identical():
    g = "harness_core.plugins.trigger_source"
    same = reg(**{g: [Ep("a", "m:Good", lambda: Good), Ep("a", "m:Good", lambda: Good)]})
    assert same.resolve("trigger_source", "a") is Good
    diff = reg(**{g: [Ep("a", "m:Good", lambda: Good), Ep("a", "n:Other", lambda: Good)]})
    with pytest.raises(PluginError, match="duplicate"):
        diff.names("trigger_source")


def test_explicit_register_and_duplicate():
    r = reg()
    r.register("trigger_source", "mine", Good)
    r.register("trigger_source", "mine", Good)  # identical: fine
    assert r.resolve("trigger_source", "mine") is Good
    with pytest.raises(PluginError, match="duplicate"):
        r.register("trigger_source", "mine", type("Other", (), {"poll": lambda self: []}))


def test_explicit_name_clashing_with_builtin_raises():
    r = reg()
    r.register("sandbox", "docker", type("Fake", (), {"create": lambda self, **k: None}))
    with pytest.raises(PluginError, match="duplicate"):
        r.names("sandbox")


def test_protocol_mismatch_at_register_and_resolve():
    with pytest.raises(PluginError, match=r"lacks required methods.*poll"):
        reg().register("trigger_source", "bad", object)
    r = reg(**{"harness_core.plugins.channel": [Ep("bad", "m:O", lambda: object)]})
    with pytest.raises(PluginError, match=r"channel plugin 'bad' lacks"):
        r.resolve("channel", "bad")


@pytest.mark.parametrize(
    ("kind", "name", "cls"),
    [
        ("channel", "cli", "CliPrompter"),
        ("channel", "callback", "CallbackPrompter"),
        ("provider", "openai-compat", "OpenAICompatProvider"),
        ("sandbox", "docker", "DockerProvider"),
        ("skill_source", "directory", "SkillIndex"),
    ],
)
def test_builtins_resolve(kind, name, cls):
    assert reg().resolve(kind, name).__name__ == cls


def test_module_level_api():
    assert "docker" in plugins.names("sandbox")
    assert isinstance(plugins.default_registry, PluginRegistry)
