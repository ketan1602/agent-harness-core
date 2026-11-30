import pytest

from harness_core.kernel.auth import ClientCredentialsTokenSource, require_secure_url
from harness_core.kernel.provider import ConfigError


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1:9/token",
        "http://localhost/token",
        "http://[::1]:9/token",
        "https://auth.example.com/token",
    ],
)
def test_accepted(url):
    assert require_secure_url(url, "u") == url


@pytest.mark.parametrize(
    "url",
    [
        "http://auth.example.com/token",
        "http://10.0.0.5/token",
        "ftp://127.0.0.1/token",
        "/token",
        "",
        "https://user:pw@auth.example.com/token",
        "https://auth.example.com/token?client_secret=x",
        "https://auth.example.com/t#frag",
    ],
)
def test_refused_without_echoing_the_url(url):
    with pytest.raises(ConfigError, match="^u ") as exc:
        require_secure_url(url, "u")
    assert url == "" or url not in str(exc.value)


def test_plain_http_token_url_refused_by_sources():
    with pytest.raises(ConfigError, match="token_url"):
        ClientCredentialsTokenSource("http://auth.example.com/t", "c", "s")
