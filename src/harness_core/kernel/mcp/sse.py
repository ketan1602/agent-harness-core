"""Server-sent-event framing: yields the data payload of each `message` event."""

from __future__ import annotations

from collections.abc import Iterable, Iterator


def iter_data(lines: Iterable[str]) -> Iterator[str]:
    """Group `data:` lines into events (a blank line ends one). Comments and other fields are ignored and
    events of a type other than `message` are skipped."""
    data: list[str] = []
    kind = "message"
    for line in lines:
        if not line:
            if data and kind == "message":
                yield "\n".join(data)
            data, kind = [], "message"
        elif line.startswith(":"):
            continue
        else:
            name, _, value = line.partition(":")
            value = value.removeprefix(" ")
            if name == "data":
                data.append(value)
            elif name == "event":
                kind = value
    if data and kind == "message":
        yield "\n".join(data)
