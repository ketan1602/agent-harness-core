"""Execution backends beyond the local subprocess sandbox: a container sandbox with real
isolation, a provider/handle contract for adding others, and an in-sandbox workspace so the
file and shell tools act on the container's files.

Not included: a Kubernetes provider, remote sandbox services, an MCP-served sandbox."""

from harness_core.kernel.sandboxes.client import SandboxClient
from harness_core.kernel.sandboxes.docker import DockerProvider
from harness_core.kernel.sandboxes.errors import (
    SandboxConfigError,
    SandboxCreateError,
    SandboxError,
    SandboxFileError,
    SandboxLost,
    SandboxTimeout,
    SandboxUnavailable,
)
from harness_core.kernel.sandboxes.protocol import ExecResult, SandboxHandle, SandboxProvider
from harness_core.kernel.sandboxes.select import sandbox_factory_from_env, select_sandbox
from harness_core.kernel.sandboxes.workspace import InSandboxWorkspace

__all__ = [
    "DockerProvider",
    "ExecResult",
    "InSandboxWorkspace",
    "SandboxClient",
    "SandboxConfigError",
    "SandboxCreateError",
    "SandboxError",
    "SandboxFileError",
    "SandboxHandle",
    "SandboxLost",
    "SandboxProvider",
    "SandboxTimeout",
    "SandboxUnavailable",
    "sandbox_factory_from_env",
    "select_sandbox",
]
