"""URL validation to guard against SSRF.

LLM-driven agents choose URLs to fetch, so every URL must be validated before a
network call: only http/https, and never an address that resolves to a
loopback, private, link-local or otherwise internal host.
"""

from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlparse

from app.logging_config import get_logger

logger = get_logger(__name__)


class UnsafeUrlError(ValueError):
    """Raised when a URL is not safe to fetch."""


def _ip_is_blocked(ip: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return True
    return (
        addr.is_private
        or addr.is_loopback
        or addr.is_link_local
        or addr.is_multicast
        or addr.is_reserved
        or addr.is_unspecified
    )


def validate_url(url: str) -> str:
    """Return a normalised, safe URL or raise :class:`UnsafeUrlError`.

    Resolves the hostname and rejects any URL pointing at an internal/private
    network range to prevent server-side request forgery.
    """
    parsed = urlparse(url.strip())
    if parsed.scheme not in ("http", "https"):
        raise UnsafeUrlError(f"Unsupported URL scheme: {parsed.scheme!r}")
    host = parsed.hostname
    if not host:
        raise UnsafeUrlError("URL has no host")

    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror as exc:
        raise UnsafeUrlError(f"Cannot resolve host {host!r}: {exc}") from exc

    for info in infos:
        ip = info[4][0]
        if _ip_is_blocked(ip):
            logger.warning("Blocked SSRF attempt to %s (resolved %s)", host, ip)
            raise UnsafeUrlError(f"Refusing to fetch internal/private address: {ip}")

    return parsed.geturl()
