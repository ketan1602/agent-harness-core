"""Workspace-state checks: changed files, protected paths and the verify exit code."""

from __future__ import annotations

from collections.abc import Callable

from harness_core.kernel.evals.case import Case
from harness_core.kernel.evals.ports import Reply
from harness_core.kernel.state import WorkspaceState


def _needs_state(
    check: Callable[[Case, WorkspaceState], str | None],
) -> Callable[[Case, Reply], str | None]:
    def run(case: Case, reply: Reply) -> str | None:
        if reply.state is None:
            return "no workspace state captured"
        return check(case, reply.state)

    return run


def _changed(case: Case, st: WorkspaceState) -> str | None:
    want = set(case.expect["changed_files"])
    extra, missing = sorted(set(st.changed) - want), sorted(want - set(st.changed))
    if extra or missing:
        return f"changed files differ from expected: unexpected {extra}, missing {missing}"
    return None


def _unchanged(case: Case, st: WorkspaceState) -> str | None:
    hit = sorted(
        p
        for p in st.changed
        for u in case.expect["unchanged"]
        if p == u or p.startswith(u.rstrip("/") + "/")
    )
    return f"files that must not change were changed: {hit}" if hit else None


def _verify(case: Case, st: WorkspaceState) -> str | None:
    if st.verify_exit == case.expect["verify_exit"]:
        return None
    return f"verify exit code {st.verify_exit}, expected {case.expect['verify_exit']}"


STATE_CHECKS: dict[str, Callable[[Case, Reply], str | None]] = {
    "changed_files": _needs_state(_changed),
    "unchanged": _needs_state(_unchanged),
    "verify_exit": _needs_state(_verify),
}
