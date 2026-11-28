"""Keys and reads over the kernel CheckpointStore, which the bridge also uses for its records.

Key layout under one run id: `state/` and `messages/` belong to the kernel checkpoints,
`tools/` to the tool-call journal and `approvals/` to the approval records.
"""

import hashlib
from typing import Any

from harness_core.kernel.protocols import CheckpointStore


def digest(text: str, size: int = 24) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:size]


def tool_key(run_id: str, call_id: str) -> str:
    """Model-supplied call ids are hashed so they can never form an invalid store key."""
    return f"{run_id}/tools/{digest(call_id)}"


def approval_key(run_id: str, request_id: str) -> str:
    return f"{run_id}/approvals/{request_id}"


def read_or_none(store: CheckpointStore, key: str) -> dict[str, Any] | None:
    try:
        return store.get(key)
    except (KeyError, FileNotFoundError):
        return None
