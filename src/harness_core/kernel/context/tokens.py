"""Deterministic token estimate (about 4 characters per token). Gateway usage is authoritative for budgets; this only decides when to compact."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from typing import Any


def estimate_tokens(messages: Sequence[Mapping[str, Any]]) -> int:
    return sum(len(json.dumps(m, default=str)) for m in messages) // 4
