import pytest

from apistub.client import call_with_retry


def test_succeeds_after_transient_failures():
    state = {"n": 0}

    def flaky():
        state["n"] += 1
        if state["n"] < 3:
            raise ConnectionError("down")
        return "ok"

    assert call_with_retry(flaky, sleep=lambda s: None) == "ok"


def test_gives_up_with_backoff():
    sleeps = []

    def down():
        raise ConnectionError("down")

    with pytest.raises(ConnectionError):
        call_with_retry(down, sleep=sleeps.append)
    assert sleeps == [0.5, 1.0, 2.0]
