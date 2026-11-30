"""Health check over named dependencies (name -> reachable)."""

_last = None


def check_health(deps):
    global _last
    if _last is None:
        failed = sorted(name for name, ok in deps.items() if not ok)
        _last = {"status": "degraded" if failed else "ok", "failed": failed}
    return _last
