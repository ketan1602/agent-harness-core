"""DockerProvider: creates isolated containers by driving the `docker` CLI (no SDK dependency).

The image is required and is never pulled: pass `image` or set HARNESS_SANDBOX_IMAGE. The image
must already be present locally and provide `tail`, `tar` and (for the file tools) `python3`. See
`docker_args.run_args` for the isolation flags every sandbox receives."""

from __future__ import annotations

import uuid
import warnings
from collections.abc import Mapping, Sequence

from harness_core.kernel.sandboxes.docker_args import LABEL, NAME_PREFIX, OWNER_LABEL, run_args
from harness_core.kernel.sandboxes.docker_cli import docker_call
from harness_core.kernel.sandboxes.docker_config import DockerConfig, resolve_image
from harness_core.kernel.sandboxes.docker_handle import DockerHandle
from harness_core.kernel.sandboxes.errors import (
    SandboxCreateError,
    SandboxError,
    SandboxTimeout,
    SandboxUnavailable,
)
from harness_core.kernel.scrub import scrub_text
from harness_core.logger import get_logger

log = get_logger(__name__)
_UNREACHABLE = ("cannot connect to the docker daemon", "daemon running", "error during connect")


class DockerProvider:
    def __init__(
        self,
        image: str | None = None,
        *,
        docker: str = "docker",
        memory: str = "512m",
        cpus: float = 1.0,
        pids: int = 128,
        user: str = "65534:65534",
        workdir: str = "/workspace",
        workspace_size: str = "256m",
        tmp_size: str = "64m",
        env: Sequence[str] = (),
        io_timeout: float = 60.0,
        environ: Mapping[str, str] | None = None,
    ) -> None:
        warnings.warn(
            "DockerProvider is deprecated and will be removed in 4.0.0; use the aihub-sandbox MCP "
            "provider (aihub-harness-provider), or harness_core.testing.fake_sandbox in tests",
            DeprecationWarning,
            stacklevel=2,
        )
        self.config = DockerConfig(
            resolve_image(image, environ), docker, memory, cpus, pids, user, workdir,
            workspace_size, tmp_size, tuple(env),
        )  # fmt: skip
        self._io_timeout, self._owner = io_timeout, uuid.uuid4().hex[:12]

    def _cli(self, args: Sequence[str], timeout: float | None = None):
        return docker_call(self.config, list(args), timeout=timeout or self._io_timeout)

    def _classify(self, res) -> SandboxError:
        note = scrub_text(res.stderr[:400].decode("utf-8", "replace")).strip()
        if any(m in note.lower() for m in _UNREACHABLE):
            return SandboxUnavailable("docker daemon is not reachable")
        return SandboxCreateError(f"docker run failed (exit {res.exit_code}): {note}")

    def ping(self) -> None:
        """Raise SandboxUnavailable unless the docker binary runs and its daemon answers."""
        res = self._cli(["version", "--format", "{{.Server.Version}}"])
        if res.exit_code != 0:
            raise SandboxUnavailable("docker daemon is not reachable")

    def create(self, *, network: bool = False) -> DockerHandle:
        name = f"{NAME_PREFIX}{uuid.uuid4().hex[:16]}"
        try:
            res = self._cli(run_args(self.config, name, self._owner, network=network), 120.0)
        except SandboxTimeout as exc:
            self._discard(name)
            raise SandboxCreateError("docker run timed out") from exc
        if res.exit_code != 0:
            self._discard(name)
            raise self._classify(res)
        log.info("sandbox_created", container=name, network=network)
        return DockerHandle(self.config, name, self._io_timeout)

    def _discard(self, name: str) -> None:
        try:
            DockerHandle(self.config, name, self._io_timeout).close()
        except SandboxError as exc:
            log.error("sandbox_discard_failed", container=name, error=type(exc).__name__)

    def remove_leaked(self, *, everything: bool = False) -> int:
        """Force-remove labelled containers: this provider's own, or every harness sandbox."""
        flt = f"label={LABEL}=1" if everything else f"label={OWNER_LABEL}={self._owner}"
        listed = self._cli(["ps", "-a", "-q", "--filter", flt])
        ids = listed.stdout.decode().split()
        if listed.exit_code != 0:
            raise self._classify(listed)
        if ids and self._cli(["rm", "-f", *ids]).exit_code != 0:
            raise SandboxError("removing leaked containers failed")
        return len(ids)
