"""Harness profile spec: pydantic model, fail-closed loader, registry linter."""

from harness_core.kernel.profile_spec.constants import CORE_HOOKS, SUPPORTED_CONTRACT_VERSIONS
from harness_core.kernel.profile_spec.lint import RULES, Violation, lint
from harness_core.kernel.profile_spec.loader import (
    ProfileLoadError,
    ProfileRejected,
    load_profile,
    parse_profile,
)
from harness_core.kernel.profile_spec.profile import Profile

__all__ = [
    "CORE_HOOKS",
    "RULES",
    "SUPPORTED_CONTRACT_VERSIONS",
    "Profile",
    "ProfileLoadError",
    "ProfileRejected",
    "Violation",
    "lint",
    "load_profile",
    "parse_profile",
]
