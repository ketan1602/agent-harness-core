"""Conformance suite factories. Each returns the real kernel composition under test."""

import pytest

from .support import Kernel, LoopKernel


@pytest.fixture
def make_kernel():
    """Smallest composition entry point: scripted provider, one tool, TierPolicy, in-memory
    approvals and telemetry."""
    return lambda **_: Kernel()


@pytest.fixture
def make_loop_kernel():
    """The agent loop with a scripted provider and in-memory telemetry."""
    return lambda **_: LoopKernel()
