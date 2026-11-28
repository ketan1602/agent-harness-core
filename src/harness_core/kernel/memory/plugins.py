"""Plugin seam for external memory services. A plugin is any object with `name`,
`recall(query, limit) -> list[str]` and `remember(text, tags=())`. Register explicitly, or
`discover()` entry points in the `harness_core.memory` group (importing third-party code, so it is
only ever called by the application on purpose).

A plugin that raises, runs past the timeout (default 5 seconds, or HARNESS_MEMORY_PLUGIN_TIMEOUT)
or returns the wrong type is dropped for that call and logged by name and error type only. It never
breaks the run or the other plugins. Recalled text is untrusted data like everything else here."""

from __future__ import annotations

import os
from importlib import metadata
from typing import Any, Protocol, runtime_checkable

from harness_core.kernel.memory.isolate import run_isolated
from harness_core.kernel.scrub import scrub_text
from harness_core.kernel.textutil import truncate
from harness_core.logger import get_logger

log = get_logger(__name__)
GROUP = "harness_core.memory"
TIMEOUT_ENV = "HARNESS_MEMORY_PLUGIN_TIMEOUT"
DEFAULT_TIMEOUT = 5.0
MAX_ITEM_CHARS = 2000


@runtime_checkable
class MemoryPlugin(Protocol):
    name: str

    def recall(self, query: str, limit: int) -> list[str]: ...

    def remember(self, text: str, tags: tuple[str, ...] = ()) -> None: ...


def _is_plugin(obj: Any) -> bool:
    return (
        isinstance(getattr(obj, "name", None), str)
        and callable(getattr(obj, "recall", None))
        and callable(getattr(obj, "remember", None))
    )


def _timeout(value: float | None) -> float:
    if value is None:
        raw = os.environ.get(TIMEOUT_ENV)
        if raw is None:
            return DEFAULT_TIMEOUT
        try:
            value = float(raw)
        except ValueError:
            raise ValueError(f"{TIMEOUT_ENV} must be a number of seconds") from None
    if value <= 0:
        raise ValueError("memory plugin timeout must be positive")
    return value


def _items(raw: Any) -> list[str] | None:
    ok = isinstance(raw, list) and all(isinstance(x, str) for x in raw)
    return [truncate(scrub_text(x), MAX_ITEM_CHARS) for x in raw] if ok else None


class PluginRegistry:
    def __init__(self, timeout: float | None = None) -> None:
        self.timeout = _timeout(timeout)
        self._plugins: dict[str, MemoryPlugin] = {}

    @property
    def names(self) -> list[str]:
        return list(self._plugins)

    def register(self, plugin: MemoryPlugin) -> None:
        if not _is_plugin(plugin) or not plugin.name:
            raise TypeError("memory plugin needs a name, recall() and remember()")
        if plugin.name in self._plugins:
            raise ValueError(f"duplicate memory plugin '{plugin.name}'")
        self._plugins[plugin.name] = plugin

    def discover(self, group: str = GROUP) -> list[str]:
        """Load and register entry points; a failing one is logged and skipped. Returns names."""
        found: list[str] = []
        for ep in metadata.entry_points(group=group):
            try:
                obj = ep.load()
                plugin = obj() if isinstance(obj, type) or not _is_plugin(obj) else obj
                self.register(plugin)
            except Exception as exc:  # noqa: BLE001 - third-party entry point: isolate and report the type
                log.warning(
                    "memory_plugin_load_failed", entry_point=ep.name, error=type(exc).__name__
                )
            else:
                found.append(plugin.name)
        return found

    def recall_all(self, query: str, limit: int = 10) -> list[str]:
        """Merge results round-robin across plugins (registration order), de-duplicated."""
        if limit < 1:
            raise ValueError("limit must be at least 1")
        calls = [(n, lambda p=p: p.recall(query, limit)) for n, p in self._plugins.items()]
        lists = []
        for name, raw in run_isolated(calls, self.timeout, "recall").items():
            items = _items(raw)
            if items is None:
                log.warning("memory_plugin_failed", plugin=name, op="recall", error="WrongType")
            else:
                lists.append(items)
        merged: list[str] = []
        for rank in range(max((len(x) for x in lists), default=0)):
            for items in lists:
                if rank < len(items) and items[rank] not in merged:
                    merged.append(items[rank])
        return merged[:limit]

    def remember_all(self, text: str, tags: tuple[str, ...] = ()) -> list[str]:
        """Offer a note to every plugin. Returns the names that accepted it."""
        calls = [(n, lambda p=p: p.remember(text, tags)) for n, p in self._plugins.items()]
        return list(run_isolated(calls, self.timeout, "remember"))
