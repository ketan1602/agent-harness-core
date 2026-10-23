"""How runner modules report progress without printing: the CLI passes in the real writer."""
from __future__ import annotations

from collections.abc import Callable

Emit = Callable[..., None]


def silent(message: str, stream: str = "out") -> None:
    """Drop a message. `stream` is "out" or "err"; the CLI decides where each goes."""
