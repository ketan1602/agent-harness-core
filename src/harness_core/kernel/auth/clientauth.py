"""Client authentication for the token endpoint (RFC 6749 section 2.3.1). The secret is held in
memory only and is excluded from repr/str; it goes in a header or the form body, never a URL."""

from __future__ import annotations

import base64
from collections.abc import Callable, MutableMapping
from urllib.parse import quote_plus

from harness_core.kernel.provider.errors import ConfigError

Form, Headers = MutableMapping[str, str], MutableMapping[str, str]


def _basic(client_id: str, secret: str, form: Form, headers: Headers) -> None:
    raw = f"{quote_plus(client_id)}:{quote_plus(secret)}".encode()
    headers["Authorization"] = "Basic " + base64.b64encode(raw).decode("ascii")


def _post(client_id: str, secret: str, form: Form, headers: Headers) -> None:
    form["client_id"], form["client_secret"] = client_id, secret


METHODS: dict[str, Callable[[str, str, Form, Headers], None]] = {
    "client_secret_basic": _basic,
    "client_secret_post": _post,
}


class ClientAuth:
    __slots__ = ("_apply", "_secret", "client_id", "method")

    def __init__(self, client_id: str, client_secret: str, method: str) -> None:
        if not client_id or not client_secret:
            raise ConfigError("client_id and client_secret must be non-empty")
        if method not in METHODS:
            raise ConfigError(f"auth_method must be one of {sorted(METHODS)}")
        self.client_id, self.method = client_id, method
        self._secret, self._apply = client_secret, METHODS[method]

    def apply(self, form: Form, headers: Headers) -> None:
        self._apply(self.client_id, self._secret, form, headers)

    def __repr__(self) -> str:
        return f"ClientAuth(client_id={self.client_id!r}, method={self.method!r})"

    __str__ = __repr__
