"""Run untrusted plugin calls concurrently under one deadline. A call that raises, or is still
running at the deadline, is dropped and logged (plugin name, operation and error type only, never
arguments or results). A hung call runs on a daemon thread: it cannot be killed, but it can no
longer block the run or the other plugins."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from typing import Any

from harness_core.logger import get_logger

log = get_logger(__name__)


class _Call:
    def __init__(self, name: str, fn: Callable[[], Any]) -> None:
        self.name, self.ok, self.value, self.error = name, False, None, ""
        self._fn = fn
        self.thread = threading.Thread(target=self._run, daemon=True, name=f"memory-plugin-{name}")

    def _run(self) -> None:
        try:
            self.value, self.ok = self._fn(), True
        except Exception as exc:  # noqa: BLE001 - third-party code: isolate, log the type, never re-raise
            self.error = type(exc).__name__


def run_isolated(
    calls: list[tuple[str, Callable[[], Any]]], timeout: float, op: str
) -> dict[str, Any]:
    started = [_Call(name, fn) for name, fn in calls]
    for call in started:
        call.thread.start()
    deadline = time.monotonic() + timeout
    results: dict[str, Any] = {}
    for call in started:
        call.thread.join(max(0.0, deadline - time.monotonic()))
        if call.thread.is_alive():
            log.warning("memory_plugin_timeout", plugin=call.name, op=op, timeout=timeout)
        elif call.ok:
            results[call.name] = call.value
        else:
            log.warning("memory_plugin_failed", plugin=call.name, op=op, error=call.error)
    return results
