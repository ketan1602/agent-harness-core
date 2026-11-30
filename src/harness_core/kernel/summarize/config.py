"""Summarization switches from the environment. Everything is off unless set; bad values are a loud error."""

from __future__ import annotations

import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from harness_core.kernel.provider.errors import ConfigError

COMPACTION_ENV = "HARNESS_SUMMARIZE_COMPACTION"
HISTORY_ENV = "HARNESS_SUMMARIZE_HISTORY"
MAX_CHARS_ENV = "HARNESS_SUMMARIZE_MAX_CHARS"
DEFAULT_MAX_CHARS, MIN_CHARS, MAX_CHARS = 600, 40, 4000
_BOOLS = {"1": True, "true": True, "on": True, "0": False, "false": False, "off": False}


def _bool(raw: str) -> bool:
    return _BOOLS[raw.lower()]


def _chars(raw: str) -> int:
    value = int(raw)
    if not MIN_CHARS <= value <= MAX_CHARS:
        raise ValueError(raw)
    return value


def _read(source: Mapping[str, str], name: str, parse: Callable[[str], object], default: object):
    raw = source.get(name, "").strip()
    if not raw:
        return default
    try:
        return parse(raw)
    except (KeyError, ValueError) as exc:
        raise ConfigError(f"{name} has an invalid value (see README, Summarization)") from exc


@dataclass(frozen=True)
class SummarizeConfig:
    compaction: bool = False
    history: bool = False
    max_chars: int = DEFAULT_MAX_CHARS

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> SummarizeConfig:
        source = os.environ if env is None else env
        return cls(
            _read(source, COMPACTION_ENV, _bool, False),
            _read(source, HISTORY_ENV, _bool, False),
            _read(source, MAX_CHARS_ENV, _chars, DEFAULT_MAX_CHARS),
        )
