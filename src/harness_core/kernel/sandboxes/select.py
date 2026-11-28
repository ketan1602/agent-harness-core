"""Choose an execution backend from HARNESS_SANDBOX: `local` (host subprocess, no isolation, tests
and trusted development only) or `docker` (container isolation). Anything else, including unset, is
a loud error: there is no silent fallback to running on the host.

docker reads HARNESS_SANDBOX_IMAGE (required), and optionally HARNESS_SANDBOX_MEMORY,
HARNESS_SANDBOX_CPUS, HARNESS_SANDBOX_PIDS, HARNESS_SANDBOX_TIMEOUT_S and HARNESS_SANDBOX_PYTHON.
Network access is never enabled from the environment."""

from __future__ import annotations

import os
from collections.abc import Callable, Mapping
from pathlib import Path

from harness_core.kernel.protocols import ToolSandbox
from harness_core.kernel.sandboxes.client import SandboxClient
from harness_core.kernel.sandboxes.docker import DockerProvider
from harness_core.kernel.sandboxes.errors import SandboxConfigError
from harness_core.kernel.tools.local_sandbox import UnsafeLocalSandbox

ENV_VAR = "HARNESS_SANDBOX"
_OPTIONAL = (  # variable -> (DockerProvider or SandboxClient argument, converter)
    ("HARNESS_SANDBOX_MEMORY", "memory", str),
    ("HARNESS_SANDBOX_CPUS", "cpus", float),
    ("HARNESS_SANDBOX_PIDS", "pids", int),
)


def _number(name: str, convert: Callable, value: str):
    try:
        return convert(value)
    except ValueError as exc:
        raise SandboxConfigError(f"{name} is not a valid {convert.__name__}") from exc


def _docker(env: Mapping[str, str]) -> Callable[[Path], ToolSandbox]:
    limits = {arg: _number(var, conv, env[var]) for var, arg, conv in _OPTIONAL if env.get(var)}
    provider = DockerProvider(environ=env, **limits)
    kw = {}
    if env.get("HARNESS_SANDBOX_TIMEOUT_S"):
        kw["timeout"] = _number(
            "HARNESS_SANDBOX_TIMEOUT_S", float, env["HARNESS_SANDBOX_TIMEOUT_S"]
        )
    if env.get("HARNESS_SANDBOX_PYTHON"):
        kw["python"] = env["HARNESS_SANDBOX_PYTHON"]
    return lambda root: SandboxClient(provider, root, **kw)


_CHOICES: dict[str, Callable[[Mapping[str, str]], Callable[[Path], ToolSandbox]]] = {
    "local": lambda env: UnsafeLocalSandbox,
    "docker": _docker,
}


def sandbox_factory_from_env(
    env: Mapping[str, str] | None = None,
) -> Callable[[Path], ToolSandbox]:
    """A factory `root -> sandbox` for the backend HARNESS_SANDBOX names."""
    env = os.environ if env is None else env
    choice = env.get(ENV_VAR, "")
    if choice not in _CHOICES:
        raise SandboxConfigError(f"{ENV_VAR} must be one of {sorted(_CHOICES)}")
    return _CHOICES[choice](env)


def select_sandbox(root: str | Path, env: Mapping[str, str] | None = None) -> ToolSandbox:
    return sandbox_factory_from_env(env)(Path(root))
