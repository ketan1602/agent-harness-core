import pytest

from harness_core.kernel.auth import TokenError, TokenExchangeSource
from harness_core.kernel.provider import ConfigError

from .support import CLIENT_ID, CLIENT_SECRET, EXCHANGE


class Subject:
    def __init__(self, value="subj-1"):
        self.value, self.calls = value, 0

    def __call__(self):
        self.calls += 1
        return self.value


def make(server, clock, subject, **kw):
    kw.setdefault("audience", "downstream")
    return TokenExchangeSource(
        server.token_url, CLIENT_ID, CLIENT_SECRET, subject, clock=clock, **kw
    )


def test_form_body_is_exactly_rfc8693(server, clock):
    src = make(server, clock, Subject("subj-1"), scope="read")
    assert src() == "at-1-for-subj-1"
    (req,) = server.token_requests()
    assert req.form == {
        "grant_type": EXCHANGE,
        "subject_token": "subj-1",
        "subject_token_type": "urn:ietf:params:oauth:token-type:access_token",
        "audience": "downstream",
        "scope": "read",
    }
    assert req.client_credentials() == (CLIENT_ID, CLIENT_SECRET)


def test_post_auth_and_custom_subject_type(server, clock):
    src = make(
        server,
        clock,
        Subject(),
        auth_method="client_secret_post",
        subject_token_type="urn:ietf:params:oauth:token-type:jwt",
    )
    src()
    form = server.token_requests()[0].form
    assert form["client_secret"] == CLIENT_SECRET
    assert form["subject_token_type"].endswith(":jwt")


def test_caches_for_same_subject_and_refreshes_at_skew(server, clock):
    server.expires_in = 100
    subject = Subject()
    src = make(server, clock, subject)
    assert src() == src() == "at-1-for-subj-1"
    assert subject.calls == 2 and len(server.token_requests()) == 1
    clock.now += 70
    assert src() == "at-2-for-subj-1"


def test_changed_subject_token_invalidates_cache(server, clock):
    subject = Subject("one")
    src = make(server, clock, subject)
    assert src() == "at-1-for-one"
    subject.value = "two"
    assert src() == "at-2-for-two"
    assert src() == "at-2-for-two" and len(server.token_requests()) == 2
    subject.value = "one"
    assert src() == "at-3-for-one"


@pytest.mark.parametrize("bad", ["", "   ", None, 7])
def test_unusable_subject_token_fails_closed(server, clock, bad):
    with pytest.raises(TokenError) as exc:
        make(server, clock, Subject(bad))()
    assert exc.value.kind == "subject_token" and not server.requests


def test_audience_is_required(server, clock):
    with pytest.raises(ConfigError):
        make(server, clock, Subject(), audience="")
