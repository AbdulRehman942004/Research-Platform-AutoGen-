"""Unit tests for SSRF URL validation."""

from __future__ import annotations

import pytest

from app.tools.safety import UnsafeUrlError, validate_url


@pytest.mark.parametrize(
    "url",
    [
        "ftp://example.com/file",
        "file:///etc/passwd",
        "http://localhost/admin",
        "http://127.0.0.1:8000/",
        "http://169.254.169.254/latest/meta-data/",  # cloud metadata
        "http://10.0.0.5/internal",
        "not-a-url",
    ],
)
def test_blocks_unsafe_urls(url: str) -> None:
    with pytest.raises(UnsafeUrlError):
        validate_url(url)


def test_allows_public_https() -> None:
    # example.com resolves to a public address.
    assert validate_url("https://example.com/page").startswith("https://example.com")
