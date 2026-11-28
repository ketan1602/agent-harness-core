"""Engine error types."""


class InvalidTransition(ValueError):
    """A run state change that the state machine forbids."""


class StaleEpoch(Exception):
    """A worker wrote with a lease epoch older than the run's current one."""


class DuplicateRun(Exception):
    """A store rejected a new run: (owner, dedupe_key) exists, so another delivery won."""


class RunCancelled(Exception):
    """Cancel was requested for this run: the worker should stop and finish as cancelled."""


class ContentRejected(ValueError):
    """A record or event carries content-like fields (prompt, reply, secret)."""
