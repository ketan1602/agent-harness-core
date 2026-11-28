"""The `docker run` argument vector. One place, so every sandbox gets every isolation flag.

Always applied: no network (unless opted in), all capabilities dropped, no-new-privileges, pids,
memory (swap disabled) and cpu limits, a read-only root filesystem with tmpfs scratch, a non-root
user, no privileged mode, no host mounts, no image pull, no forwarded host environment (only
variable names the caller listed, with the value read by the docker CLI from its own environment),
a unique name and a label so leaked containers can be found and removed."""

from __future__ import annotations

from harness_core.kernel.sandboxes.docker_config import DockerConfig

LABEL = "harness.sandbox"
OWNER_LABEL = "harness.sandbox.owner"
NAME_PREFIX = "harness-sbx-"
FIXED_ENV = ("HOME=/tmp", "PYTHONDONTWRITEBYTECODE=1")  # literals, not host values


def _tmpfs(cfg: DockerConfig) -> list[str]:
    uid, gid = cfg.uid_gid
    work = f"{cfg.workdir}:rw,nosuid,nodev,exec,size={cfg.workspace_size},uid={uid},gid={gid}"
    return [
        "--tmpfs",
        f"/tmp:rw,nosuid,nodev,noexec,size={cfg.tmp_size},mode=1777",
        "--tmpfs",
        work,
    ]


def run_args(cfg: DockerConfig, name: str, owner: str, *, network: bool) -> list[str]:
    args = [
        "run", "--detach", "--init", "--pull", "never",
        "--name", name,
        "--label", f"{LABEL}=1", "--label", f"{OWNER_LABEL}={owner}",
        "--network", "bridge" if network else "none",
        "--cap-drop", "ALL",
        "--security-opt", "no-new-privileges",
        "--pids-limit", str(cfg.pids),
        "--memory", cfg.memory, "--memory-swap", cfg.memory,
        "--cpus", str(cfg.cpus),
        "--read-only", *_tmpfs(cfg),
        "--user", cfg.user,
        "--workdir", cfg.workdir,
    ]  # fmt: skip
    for pair in FIXED_ENV:
        args += ["--env", pair]
    for env_name in cfg.env:
        args += ["--env", env_name]  # name only: never a value on the command line
    # The entrypoint is replaced so the image cannot change what keeps the container alive.
    return [*args, "--entrypoint", "tail", cfg.image, "-f", "/dev/null"]
