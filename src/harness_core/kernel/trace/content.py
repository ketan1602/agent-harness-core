"""DEVELOPMENT-ONLY content recorder for exact message replay.

Off by default: construction requires HARNESS_DEV_CONTENT=1 and a caller-supplied path. It writes
prompt and reply text, so its output must never be shared, attached to tickets or stored with shared
traces (decision D5). Production content belongs in the redacted eval store, not here.
"""

from __future__ import annotations

import json
import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any

ENV_FLAG = "HARNESS_DEV_CONTENT"


class ContentRecorder:
    def __init__(self, path: Path | str) -> None:
        if os.environ.get(ENV_FLAG) != "1":
            raise RuntimeError(f"content recording is development-only; set {ENV_FLAG}=1 to enable")
        self._path = Path(path)

    def record(self, run_id: str, seq: int, message: Mapping[str, Any]) -> None:
        row = {"run_id": run_id, "n": seq, "message": dict(message)}
        with self._path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, default=str) + "\n")
