"""Mutation check: break one safety floor at a time in a TEMPORARY COPY of the kernel and require
the conformance suite to go red. The real tree is never written (its hash is compared before and
after). A mutation whose target text is not found exactly once fails loudly.

Usage: python -m harness_core.kernel.evals.mutation [name ...]   (no names = all)
Needs a source checkout: the conformance tests live in the repository, not in the wheel.
Exit 0 only if the clean copy is green and every mutation is detected."""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import harness_core
from harness_core.kernel.evals.mutation_hardline import HARDLINE_MUTATIONS

PKG = Path(harness_core.__file__).resolve().parent
_IGNORE = shutil.ignore_patterns("__pycache__", ".pytest_cache", "*.pyc")
_CONF = Path("tests/kernel/conformance")
_SUPPORT = ("tests/__init__.py", "tests/conftest.py", "tests/kernel/__init__.py", "pyproject.toml")
_LOOP = ("__init__.py", "helpers.py")
_DECIDE = (
    '    if not asked and not any(r.matches(call) for r in rules.allow):\n        return "deny"\n'
)
_VERIFY = "        if code == 0:\n            return r.COMPLETED, r.VERIFIED\n"

# name -> (file under harness_core/kernel/, exact text that must occur once, replacement)
MUTATIONS: dict[str, tuple[str, str, str]] = {
    "default_deny": ("policy/decide.py", _DECIDE, '    if False:\n        return "deny"\n'),
    "irreversible_ask": (
        "loop/executor.py",
        'if decision == "allow" and risk is',
        "if False and risk is",
    ),
    "verify_veto": ("loop/verify.py", _VERIFY, _VERIFY.replace("code == 0", "True")),
    "single_use_approval": ("approvals/memory.py", 'update={"status": "consumed"}', "update={}"),
    "self_approval": ("approvals/memory.py", "or approver == req.actor:", "or False:"),
    "call_bound_grant": ("approvals/memory.py", " or req.call_hash != full_call_hash(call):", ":"),
    "compaction_hook": ("loop/hooks.py", "if self._compactor is None or not", "if True or not"),
    "trace_always_on": ("loop/tracer.py", "self._telemetry.emit(", "(lambda _e: None)("),
    "scrubbing": (
        "scrub.py",
        "def scrub_text(text: str) -> str:\n",
        "def scrub_text(text: str) -> str:\n    return text\n",
    ),
    "hard_limits": ("loop/limits.py", "(steps >= self.max_steps,", "(False,"),
    "idempotent_only_retry": (
        "loop/executor.py",
        "retryable and tool.idempotent and",
        "retryable and True and",
    ),
    "profile_core_hooks": (
        "profile_spec/sections.py",
        "if tuple(chain[: len(CORE_HOOKS)]) != CORE_HOOKS:",
        "if False:",
    ),
    **HARDLINE_MUTATIONS,
}


def find_repo() -> Path:
    """The checkout that holds the conformance tests, found by walking up from the package."""
    for parent in PKG.parents:
        if (parent / _CONF).is_dir() and (parent / "pyproject.toml").is_file():
            return parent
    raise RuntimeError(
        f"no source checkout with {_CONF} above {PKG}; run from a repository checkout"
    )


def tree_hash(repo: Path) -> str:
    h = hashlib.sha256()
    for base in (PKG, repo / _CONF):
        for p in sorted(base.rglob("*")):
            if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc":
                h.update(p.as_posix().encode())
                h.update(p.read_bytes())
    return h.hexdigest()


def copy_repo(repo: Path, dest: Path) -> Path:
    shutil.copytree(PKG, dest / "src" / "harness_core", ignore=_IGNORE)
    shutil.copytree(repo / _CONF, dest / _CONF, ignore=_IGNORE)
    for rel in _SUPPORT:
        (dest / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(repo / rel, dest / rel)
    for name in _LOOP:
        (dest / "tests/kernel/loop").mkdir(parents=True, exist_ok=True)
        shutil.copy2(repo / "tests/kernel/loop" / name, dest / "tests/kernel/loop" / name)
    return dest


def apply(root: Path, name: str) -> None:
    rel, old, new = MUTATIONS[name]
    path = root / "src" / "harness_core" / "kernel" / rel
    text = path.read_text(encoding="utf-8")
    if text.count(old) != 1:
        raise RuntimeError(
            f"mutation '{name}': expected one occurrence of its target in {rel}, found {text.count(old)} (source drifted, update the table)"
        )
    path.write_text(text.replace(old, new), encoding="utf-8")


def _run(root: Path, *argv: str) -> subprocess.CompletedProcess:
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": str(root / "src")}
    return subprocess.run(
        [sys.executable, *argv], cwd=root, env=env, capture_output=True, text=True, check=False
    )


def conformance(root: Path) -> tuple[int, str]:
    """Run the conformance suite against the copy; refuse if it would import the real package."""
    probe = _run(root, "-c", "import harness_core; print(harness_core.__file__)")
    if probe.returncode or not Path(probe.stdout.strip()).resolve().is_relative_to(root.resolve()):
        raise RuntimeError(
            f"the copy at {root} does not import its own harness_core: {probe.stdout.strip()} {probe.stderr[-200:]}"
        )
    p = _run(root, "-m", "pytest", str(_CONF), "-q", "-rf", "-p", "no:cacheprovider")
    return p.returncode, p.stdout


def check(names: list[str] | None = None) -> dict[str, str]:
    """Return {problem-key: message}; empty means green when clean and red under every mutation."""
    unknown = [n for n in names or () if n not in MUTATIONS]
    if unknown:
        raise KeyError(f"unknown mutation(s) {unknown}; known: {sorted(MUTATIONS)}")
    repo, problems = find_repo(), {}
    before = tree_hash(repo)
    with tempfile.TemporaryDirectory() as tmp:
        code, _ = conformance(copy_repo(repo, Path(tmp) / "clean"))
        if code != 0:
            problems["clean"] = f"conformance is not green on an unmutated copy (exit {code})"
        for name in names or MUTATIONS:
            root = copy_repo(repo, Path(tmp) / name)
            apply(root, name)
            code, out = conformance(root)
            failed = [line for line in out.splitlines() if line.startswith("FAILED")]
            verdict = "RED (detected)" if code == 1 and failed else "NOT DETECTED"
            sys.stdout.write(f"{name:24s} {verdict}  {len(failed)} failing test(s)\n")
            if code != 1 or not failed:
                problems[name] = f"conformance did not go red under mutation '{name}' (exit {code})"
    if tree_hash(repo) != before:
        problems["real_tree"] = "the real source or tests changed during mutation checking"
    return problems


def main(argv: list[str]) -> int:
    bad = check(argv or None)
    for key, msg in bad.items():
        sys.stderr.write(f"FAIL {key}: {msg}\n")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
