"""Profile loader: YAML to a validated Profile, or a ProfileLoadError. Never a partial profile."""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import ValidationError

from harness_core.kernel.profile_spec.profile import Profile


class ProfileLoadError(Exception):
    """The file is unreadable, not a mapping, or fails the spec (missing required section,
    unknown key, bad hook chain)."""


class ProfileRejected(ProfileLoadError):
    """The profile parsed but the linter found violations; carries them."""

    def __init__(self, violations: list) -> None:
        super().__init__("; ".join(f"{v.rule}: {v.message}" for v in violations))
        self.violations = violations


def parse_profile(path: str | Path) -> Profile:
    try:
        data = yaml.safe_load(Path(path).read_text())
    except (OSError, yaml.YAMLError) as exc:
        raise ProfileLoadError(f"{path}: cannot read profile: {exc}") from exc
    if not isinstance(data, dict):
        raise ProfileLoadError(f"{path}: profile must be a YAML mapping")
    try:
        return Profile.model_validate(data)
    except ValidationError as exc:
        raise ProfileLoadError(f"{path}: {exc}") from exc


def load_profile(path: str | Path) -> Profile:
    """Load-time entry point: parse, then lint. Any violation means the profile does not load."""
    from harness_core.kernel.profile_spec.lint import lint

    profile = parse_profile(path)
    if violations := lint(profile):
        raise ProfileRejected(violations)
    return profile
