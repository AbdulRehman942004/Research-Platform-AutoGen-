"""Centralised logging setup.

Use ``get_logger(__name__)`` in each module instead of ``print()`` so tool and
agent activity is traceable with timestamps and module names.
"""

from __future__ import annotations

import logging

from app.config import get_settings

_CONFIGURED = False


def configure_logging() -> None:
    """Configure the root logger once, based on the ``LOG_LEVEL`` setting."""
    global _CONFIGURED
    if _CONFIGURED:
        return
    level = getattr(logging, get_settings().log_level.upper(), logging.INFO)
    logging.basicConfig(
        level=level,
        format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
        datefmt="%H:%M:%S",
    )
    # Quiet down noisy third-party loggers.
    for noisy in ("httpx", "httpcore", "openai", "urllib3", "duckduckgo_search"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    _CONFIGURED = True


def get_logger(name: str) -> logging.Logger:
    """Return a configured logger for the given module name."""
    configure_logging()
    return logging.getLogger(name)
