"""Skill failures are loud and always name the skill and the problem."""


class SkillError(Exception):
    """A skill is unlisted, missing, malformed, tampered with, or a request about it is refused."""
