from apistub.config import get_port


def test_default_port():
    assert get_port() == 8080
