"""Health check over named dependencies (name -> reachable)."""


def check_health(deps):
    failed = sorted(name for name, ok in deps.items() if not ok)
    return {"status": "degraded" if failed else "ok", "failed": failed}
