"""Typed sandbox failures. Callers can tell a missing runtime from a refused file operation."""

from __future__ import annotations


class SandboxError(Exception):
    """Base class. A raised SandboxError means the sandbox itself failed."""


class SandboxConfigError(SandboxError):
    """A required setting is missing or invalid. The message names the variable, never a value."""


class SandboxUnavailable(SandboxError):
    """The container runtime binary is missing or its daemon cannot be reached."""


class SandboxCreateError(SandboxError):
    """The runtime answered but refused to create the sandbox (for example: image not present)."""


class SandboxTimeout(SandboxError):
    """A call exceeded its wall-clock budget."""


class SandboxLost(SandboxError):
    """The sandbox was closed after a failure or a timeout. Its workspace is gone for good."""


class SandboxFileError(SandboxError):
    """A file operation was refused (missing, unreadable, too large). The sandbox is healthy."""
