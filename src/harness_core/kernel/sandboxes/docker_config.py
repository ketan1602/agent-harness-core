"""Validated settings for the container provider, and the environment its CLI child gets."""

from __future__ import annotations

import os
import re
from collections.abc import Mapping
from dataclasses import dataclass

from harness_core.kernel.sandboxes.errors import SandboxConfigError

IMAGE_ENV = "HARNESS_SANDBOX_IMAGE"
_SIZE = re.compile(r"^[1-9]\d*[bkmg]$", re.IGNORECASE)
_USER = re.compile(r"^([1-9]\d*):([1-9]\d*)$")
_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
# Only what the docker CLI itself needs to find its daemon; never forwarded into the container.
_CLI_ENV = (
    "PATH", "HOME", "TMPDIR", "XDG_RUNTIME_DIR", "DOCKER_HOST", "DOCKER_CONFIG",
    "DOCKER_CONTEXT", "DOCKER_TLS_VERIFY", "DOCKER_CERT_PATH",
)  # fmt: skip


@dataclass(frozen=True)
class DockerConfig:
    image: str
    docker: str
    memory: str
    cpus: float
    pids: int
    user: str
    workdir: str
    workspace_size: str
    tmp_size: str
    env: tuple[str, ...]

    def __post_init__(self) -> None:
        checks = (
            (bool(self.image) and not self.image.startswith("-") and " " not in self.image,
             IMAGE_ENV),
            (bool(self.docker), "docker"),
            (bool(_SIZE.match(self.memory)), "memory"),
            (bool(_SIZE.match(self.workspace_size)), "workspace_size"),
            (bool(_SIZE.match(self.tmp_size)), "tmp_size"),
            (self.cpus > 0, "cpus"),
            (self.pids > 0, "pids"),
            (bool(_USER.match(self.user)), "user (a non-root numeric uid:gid)"),
            (self.workdir.startswith("/") and self.workdir != "/", "workdir"),
            (all(_NAME.match(n) for n in self.env), "env (variable names only, no values)"),
        )  # fmt: skip
        bad = [name for ok, name in checks if not ok]
        if bad:
            raise SandboxConfigError(f"invalid sandbox setting(s): {', '.join(bad)}")

    @property
    def uid_gid(self) -> tuple[str, str]:
        return _USER.match(self.user).groups()  # validated above


def resolve_image(image: str | None, env: Mapping[str, str] | None = None) -> str:
    value = image or (os.environ if env is None else env).get(IMAGE_ENV, "")
    if not value:
        raise SandboxConfigError(f"sandbox image not set: pass image or set {IMAGE_ENV}")
    return value


def cli_env(forward: tuple[str, ...]) -> dict[str, str]:
    """Environment for the docker CLI process: its own needs plus the explicitly named variables
    (`docker run -e NAME` reads the value from here, so it never appears on a command line)."""
    return {k: os.environ[k] for k in (*_CLI_ENV, *forward) if k in os.environ}
