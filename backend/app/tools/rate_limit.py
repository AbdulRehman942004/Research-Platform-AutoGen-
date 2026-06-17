"""Minimal thread-safe rate limiting for external APIs.

A :class:`RateLimiter` enforces a minimum interval between calls so a single
research session cannot hammer a rate-limited provider. Used as a guard before
each web-search / paper-search request.
"""

from __future__ import annotations

import threading
import time


class RateLimiter:
    """Blocks until at least ``min_interval`` seconds have passed since last call."""

    def __init__(self, min_interval: float) -> None:
        self._min_interval = min_interval
        self._last = 0.0
        self._lock = threading.Lock()

    def wait(self) -> None:
        """Sleep just long enough to respect the configured minimum interval."""
        with self._lock:
            now = time.monotonic()
            elapsed = now - self._last
            if elapsed < self._min_interval:
                time.sleep(self._min_interval - elapsed)
            self._last = time.monotonic()
