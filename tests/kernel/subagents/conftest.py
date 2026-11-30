import faulthandler

import pytest


@pytest.fixture(autouse=True)
def _global_timeout():
    """A deadlock must fail the run instead of hanging it: dump all stacks and exit."""
    faulthandler.dump_traceback_later(120, exit=True)
    yield
    faulthandler.cancel_dump_traceback_later()
