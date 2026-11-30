"""One entry-point registry for channel, provider, sandbox, skill_source and trigger_source
plugins. Memory plugins keep their own mechanism (`kernel.memory.plugins`).

Names come from three places: core's built-ins, programmatic `register()`, and entry points in
the group `harness_core.plugins.<kind>`. Listing names reads entry-point metadata only; resolving
one name imports only that plugin. The same name from two sources raises unless both point at the
same target. `resolve` returns the registered class or factory, not an instance."""

from __future__ import annotations

import importlib
from collections.abc import Callable
from importlib import metadata
from typing import Any

from harness_core.kernel.plugins import kinds
from harness_core.logger import get_logger

log = get_logger(__name__)
Source = tuple[object, Callable[[], Any]]  # (identity of the target, loader)


class PluginError(Exception):
    """Unknown kind or name, duplicate name, load failure, or a plugin that fails its port."""


def _import(spec: str) -> Any:
    module, _, attr = spec.partition(":")
    return getattr(importlib.import_module(module), attr)


class PluginRegistry:
    def __init__(self, entry_points: Callable[..., Any] = metadata.entry_points) -> None:
        self._entry_points = entry_points
        self._explicit: dict[str, dict[str, Any]] = {k: {} for k in kinds.REQUIRED}
        self._loaded: dict[tuple[str, str], Any] = {}

    def _check_kind(self, kind: str) -> None:
        if kind not in kinds.REQUIRED:
            raise PluginError(f"unknown plugin kind '{kind}'; kinds: {sorted(kinds.REQUIRED)}")

    def register(self, kind: str, name: str, plugin: Any) -> None:
        """Register a class or factory directly (tests, local development)."""
        self._check_kind(kind)
        self._verify(kind, name, plugin)
        existing = self._explicit[kind].get(name)
        if existing is not None and existing is not plugin:
            raise PluginError(f"duplicate {kind} plugin '{name}'")
        self._explicit[kind][name] = plugin

    def _sources(self, kind: str) -> dict[str, Source]:
        found: dict[str, Source] = {}

        def add(name: str, source: Source) -> None:
            if name in found and found[name][0] != source[0]:
                raise PluginError(f"duplicate {kind} plugin '{name}' from different targets")
            found.setdefault(name, source)

        for name, spec in kinds.BUILTINS[kind].items():
            add(name, (spec, lambda s=spec: _import(s)))
        for ep in self._entry_points(group=kinds.group(kind)):
            add(ep.name, (ep.value, ep.load))
        for name, obj in self._explicit[kind].items():
            add(name, (obj, lambda o=obj: o))
        return found

    def names(self, kind: str) -> list[str]:
        self._check_kind(kind)
        return sorted(self._sources(kind))

    def _verify(self, kind: str, name: str, plugin: Any) -> None:
        missing = [m for m in kinds.REQUIRED[kind] if not callable(getattr(plugin, m, None))]
        if missing:
            raise PluginError(f"{kind} plugin '{name}' lacks required methods: {missing}")

    def resolve(self, kind: str, name: str) -> Any:
        self._check_kind(kind)
        if (kind, name) in self._loaded:
            return self._loaded[(kind, name)]
        sources = self._sources(kind)
        if name not in sources:
            raise PluginError(f"no {kind} plugin '{name}'; available: {sorted(sources)}")
        try:
            plugin = sources[name][1]()
        except Exception as exc:
            log.warning("plugin_load_failed", kind=kind, plugin=name, error=type(exc).__name__)
            raise PluginError(f"{kind} plugin '{name}' failed to load: {exc}") from exc
        self._verify(kind, name, plugin)
        self._loaded[(kind, name)] = plugin
        return plugin


default_registry = PluginRegistry()
register = default_registry.register
names = default_registry.names
resolve = default_registry.resolve
