"""Endpoint URL validation: https always, plain http only for a loopback host. Credentials,
query strings and fragments in the URL are refused so a secret can never travel in one."""

from __future__ import annotations

import ipaddress
from urllib.parse import urlsplit

from harness_core.kernel.provider.errors import ConfigError


def is_loopback(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def require_secure_url(url: str, label: str) -> str:
    """Return the stripped URL or raise ConfigError naming `label` (never the URL)."""
    text = (url or "").strip()
    parts = urlsplit(text)
    host = parts.hostname or ""
    if parts.scheme not in ("http", "https") or not host:
        raise ConfigError(f"{label} must be an absolute http(s) URL")
    if parts.scheme == "http" and not is_loopback(host):
        raise ConfigError(f"{label} must use https (plain http is allowed for loopback only)")
    if parts.username is not None or parts.password is not None:
        raise ConfigError(f"{label} must not embed credentials")
    if parts.query or parts.fragment:
        raise ConfigError(f"{label} must not carry a query string or fragment")
    return text
