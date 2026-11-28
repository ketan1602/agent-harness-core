"""Interactive approval prompts: a safe summary of the pending call and a way to ask a human.

A prompter returns exactly one of `grant`, `deny` or `timeout`. There is no default answer:
end of input, junk input and silence are never a grant.
"""

from __future__ import annotations

import queue
import re
import threading
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, Literal, Protocol, TextIO

from harness_core.kernel.scrub import REDACTED, scrub_text
from harness_core.kernel.textutil import truncate

Answer = Literal["grant", "deny", "timeout"]
SUMMARY_LIMIT = 200
_SENSITIVE_KEY = re.compile(r"(?i)token|secret|passw|api[_-]?key|credential|authorization")
_YES = {"y", "yes"}


@dataclass(frozen=True)
class ApprovalPrompt:
    request_id: str
    tool: str
    risk: str
    arguments: str  # scrubbed and truncated; never the raw arguments
    rule: str | None = None


def _mask(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {
            k: REDACTED if _SENSITIVE_KEY.search(str(k)) else _mask(v) for k, v in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [_mask(v) for v in value]
    return value


def summarize_arguments(arguments: Mapping[str, Any], limit: int = SUMMARY_LIMIT) -> str:
    """Secret-looking values are masked by key name and by pattern, then the text is truncated."""
    text = ", ".join(f"{k}={v!r}" for k, v in _mask(arguments).items())
    return truncate(scrub_text(text), limit)


def build_prompt(
    request_id: str,
    tool: str,
    risk: str,
    arguments: Mapping[str, Any],
    rule: str | None = None,
) -> ApprovalPrompt:
    return ApprovalPrompt(
        request_id,
        scrub_text(tool),
        str(risk),
        summarize_arguments(arguments),
        truncate(scrub_text(rule), SUMMARY_LIMIT) if rule else None,
    )


class Prompter(Protocol):
    def ask(self, summary: ApprovalPrompt, timeout_s: float) -> Answer: ...


class CallbackPrompter:
    """Delegates to a function `(summary, timeout_s) -> answer`; for tests and embedding."""

    def __init__(self, fn: Callable[[ApprovalPrompt, float], Answer]) -> None:
        self._fn = fn

    def ask(self, summary: ApprovalPrompt, timeout_s: float) -> Answer:
        return self._fn(summary, timeout_s)


class CliPrompter:
    """Prints the summary and reads one y/n line with a real timeout.

    One daemon reader thread owns the input stream. A line typed after a timeout, before the next
    question, is discarded, so a late answer can never approve a different request.
    """

    def __init__(self, stdin: TextIO, stdout: TextIO) -> None:
        self._in, self._out = stdin, stdout
        self._lines: queue.Queue[str | None] = queue.Queue()
        self._reader: threading.Thread | None = None

    def ask(self, summary: ApprovalPrompt, timeout_s: float) -> Answer:
        self._drain()  # anything typed before this question is not an answer to it
        self._out.write(self._render(summary))
        self._out.flush()
        self._start_reader()
        try:
            line = self._lines.get(timeout=max(timeout_s, 0.0))
        except queue.Empty:
            return "timeout"
        return "grant" if line is not None and line.strip().lower() in _YES else "deny"

    @staticmethod
    def _render(s: ApprovalPrompt) -> str:
        rule = f"  rule: {s.rule}\n" if s.rule else ""
        return (
            f"Approval needed [{s.request_id}]\n  tool: {s.tool}\n  risk: {s.risk}\n"
            f"  arguments: {s.arguments}\n{rule}Approve? [y/N]: "
        )

    def _start_reader(self) -> None:
        if self._reader is None or not self._reader.is_alive():
            self._reader = threading.Thread(target=self._pump, daemon=True)
            self._reader.start()

    def _pump(self) -> None:
        while True:
            line = self._in.readline()
            self._lines.put(line or None)  # empty string is end of input
            if not line:
                return

    def _drain(self) -> None:
        try:
            while True:
                stale = self._lines.get_nowait()
                if stale is None:
                    self._lines.put(None)  # end of input stays visible
                    return
        except queue.Empty:
            return
