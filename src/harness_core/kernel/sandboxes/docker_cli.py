"""One call to the docker CLI: a minimal environment, a timeout and capped output."""

from __future__ import annotations

from collections.abc import Sequence

from harness_core.kernel.sandboxes.docker_config import DockerConfig, cli_env
from harness_core.kernel.sandboxes.process import run_capped
from harness_core.kernel.sandboxes.protocol import ExecResult


def docker_call(
    cfg: DockerConfig,
    args: Sequence[str],
    *,
    timeout: float,
    max_bytes: int = 1_000_000,
    stdin: bytes | None = None,
) -> ExecResult:
    return run_capped(
        [cfg.docker, *args],
        env=cli_env(cfg.env),
        timeout=timeout,
        max_bytes=max_bytes,
        stdin=stdin,
    )
