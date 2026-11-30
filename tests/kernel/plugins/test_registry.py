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
    def ask(self, *a, **k):
        return None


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


def test_kinds_are_the_closed_four():
    assert set(plugins.KINDS) == {"channel", "provider", "sandbox", "skill_source"}


def test_trigger_source_is_no_longer_a_kind():
    # run-engine owns trigger sources (aihub_run_engine/triggers/registry.py)
    with pytest.raises(PluginError, match="unknown plugin kind"):
        reg().names("trigger_source")
    with pytest.raises(PluginError, match="unknown plugin kind"):
        reg().register("trigger_source", "x", Good)


def test_entry_point_discovery_and_resolve():
    r = reg(**{"harness_core.plugins.channel": [Ep("cron", "m:Good", lambda: Good)]})
    assert "cron" in r.names("channel")
    assert r.resolve("channel", "cron") is Good


def test_real_distribution_entry_point(tmp_path, monkeypatch):
    dist = tmp_path / "fakeplug-1.0.dist-info"
    dist.mkdir()
    (dist / "METADATA").write_text("Metadata-Version: 2.1\nName: fakeplug\nVersion: 1.0\n")
    (dist / "entry_points.txt").write_text(
        "[harness_core.plugins.channel]\nreal = fakeplug_mod:Good\n"
    )
    (tmp_path / "fakeplug_mod.py").write_text(
        "class Good:\n    def ask(self, *a, **k):\n        return None\n"
    )
    monkeypatch.syspath_prepend(str(tmp_path))
    r = PluginRegistry()
    assert "real" in r.names("channel")
    assert r.resolve("channel", "real").__name__ == "Good"
    sys.modules.pop("fakeplug_mod", None)


def test_missing_name_error_names_kind_and_available():
    with pytest.raises(PluginError, match=r"no sandbox plugin 'zzz'.*docker"):
        reg().resolve("sandbox", "zzz")


def test_lazy_loading_only_requested_plugin_is_imported():
    def boom():
        raise RuntimeError("must not import")

    r = reg(
        **{
            "harness_core.plugins.channel": [
                Ep("ok", "m:Good", lambda: Good),
                Ep("broken", "m:X", boom),
            ]
        }
    )
    assert {"broken", "ok"} <= set(r.names("channel"))
    assert r.resolve("channel", "ok") is Good
    with pytest.raises(PluginError, match="failed to load"):
        r.resolve("channel", "broken")


def test_builtins_are_not_imported_until_resolved():
    sys.modules.pop("harness_core.kernel.sandboxes.docker", None)
    r = reg()
    assert "docker" in r.names("sandbox")
    assert "harness_core.kernel.sandboxes.docker" not in sys.modules


def test_duplicate_across_distributions_raises_unless_identical():
    g = "harness_core.plugins.channel"
    same = reg(**{g: [Ep("a", "m:Good", lambda: Good), Ep("a", "m:Good", lambda: Good)]})
    assert same.resolve("channel", "a") is Good
    diff = reg(**{g: [Ep("a", "m:Good", lambda: Good), Ep("a", "n:Other", lambda: Good)]})
    with pytest.raises(PluginError, match="duplicate"):
        diff.names("channel")


def test_explicit_register_and_duplicate():
    r = reg()
    r.register("channel", "mine", Good)
    r.register("channel", "mine", Good)  # identical: fine
    assert r.resolve("channel", "mine") is Good
    with pytest.raises(PluginError, match="duplicate"):
        r.register("channel", "mine", type("Other", (), {"ask": lambda self, *a, **k: None}))


def test_explicit_name_clashing_with_builtin_raises():
    r = reg()
    r.register("sandbox", "docker", type("Fake", (), {"create": lambda self, **k: None}))
    with pytest.raises(PluginError, match="duplicate"):
        r.names("sandbox")


def test_protocol_mismatch_at_register_and_resolve():
    with pytest.raises(PluginError, match=r"lacks required methods.*ask"):
        reg().register("channel", "bad", object)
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
