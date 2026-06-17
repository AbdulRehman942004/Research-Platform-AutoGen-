"""Shared pytest fixtures and environment setup for the test suite."""

from __future__ import annotations

import os

import pytest

# Ensure tests never depend on a real key or hit a real provider by default.
os.environ.setdefault("OPENAI_API_KEY", "test-key")
os.environ.setdefault("LLM_MODEL", "gpt-4o")
os.environ.setdefault("TAVILY_API_KEY", "")

from app.tools.metadata_store import MetadataStore  # noqa: E402


@pytest.fixture
def store() -> MetadataStore:
    return MetadataStore()
