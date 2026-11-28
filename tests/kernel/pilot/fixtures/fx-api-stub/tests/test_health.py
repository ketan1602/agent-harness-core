from apistub.health import check_health


def test_all_up():
    assert check_health({"db": True, "cache": True}) == {"status": "ok", "failed": []}


def test_degraded():
    assert check_health({"db": True, "cache": False}) == {"status": "degraded", "failed": ["cache"]}
