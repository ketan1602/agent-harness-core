"""Profile linter: every rule registered in RULES; lint() runs them all."""

# importing floors and structure registers their rules
from harness_core.kernel.profile_spec.lint import floors, structure  # noqa: F401
from harness_core.kernel.profile_spec.lint.registry import RULES, Violation
from harness_core.kernel.profile_spec.profile import Profile


def lint(profile: Profile) -> list[Violation]:
    return [Violation(rid, msg) for rid, fn in RULES.items() for msg in fn(profile)]


__all__ = ["RULES", "Violation", "lint"]
