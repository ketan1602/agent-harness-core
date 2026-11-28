"""Profiles: named compositions of the kernel. A new profile adds a module and a registry entry."""

from harness_core.kernel.profiles.coding import coding_loop, coding_policy

PROFILES = {"coding": coding_loop}

__all__ = ["PROFILES", "coding_loop", "coding_policy"]
