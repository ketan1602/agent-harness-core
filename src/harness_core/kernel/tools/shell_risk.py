"""Risk classification of an argv, by program name through a dispatch table. The tool only declares
the tier; the policy decides what a tier needs. Anything that can run other commands (sh, env,
xargs, sudo ...) or is destructive or networked is IRREVERSIBLE_WRITE: it cannot be proven safe."""

from __future__ import annotations

import os
from collections.abc import Callable, Sequence

from harness_core.kernel.contracts import RiskTier

_ALWAYS_IRREVERSIBLE = (
    "rm", "rmdir", "dd", "mkfs", "shred", "curl", "wget", "scp", "ssh", "sudo", "su", "sh",
    "bash", "zsh", "env", "xargs", "eval", "nohup", "kill", "pkill", "chmod", "chown", "mv",
    "docker", "kubectl", "helm",
)  # fmt: skip
_READ_ONLY = ("ls", "pwd", "cat", "head", "tail", "wc", "grep", "echo")
_GIT_READ = frozenset({"status", "diff", "log", "show", "branch", "blame"})
_GIT_DESTRUCTIVE = frozenset(
    {
        "push",
        "reset",
        "clean",
        "rebase",
        "filter-branch",
        "gc",
        "checkout",
        "restore",
        "remote",
        "config",
    }
)


def _git(argv: Sequence[str]) -> RiskTier:
    sub = next((a for a in argv[1:] if not a.startswith("-")), "")
    if sub in _GIT_READ:
        return RiskTier.READ
    destructive = sub in _GIT_DESTRUCTIVE or any(a in ("--force", "-f", "--hard") for a in argv)
    return RiskTier.IRREVERSIBLE_WRITE if destructive or not sub else RiskTier.REVERSIBLE_WRITE


def _find(argv: Sequence[str]) -> RiskTier:
    bad = any(a in ("-delete", "-exec", "-execdir", "-ok") for a in argv)
    return RiskTier.IRREVERSIBLE_WRITE if bad else RiskTier.READ


_BY_PROGRAM: dict[str, Callable[[Sequence[str]], RiskTier]] = {
    **{p: (lambda _: RiskTier.IRREVERSIBLE_WRITE) for p in _ALWAYS_IRREVERSIBLE},
    **{p: (lambda _: RiskTier.READ) for p in _READ_ONLY},
    "git": _git,
    "find": _find,
}


def classify_argv(argv: Sequence[str]) -> RiskTier:
    if not argv:
        return RiskTier.IRREVERSIBLE_WRITE
    return _BY_PROGRAM.get(os.path.basename(argv[0]), lambda _: RiskTier.REVERSIBLE_WRITE)(argv)
