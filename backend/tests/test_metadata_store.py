"""Unit tests for the per-session metadata store."""

from __future__ import annotations

from app.tools.metadata_store import MetadataStore


def test_sequential_citation_ids(store: MetadataStore) -> None:
    a = store.add(source_type="web", title="A", url="https://a.example")
    b = store.add(source_type="paper", title="B", url="https://b.example")
    assert a.citation_id == 1
    assert b.citation_id == 2
    assert len(store) == 2


def test_duplicate_url_returns_same_record(store: MetadataStore) -> None:
    a = store.add(source_type="web", title="A", url="https://a.example")
    again = store.add(source_type="web", title="A (dup)", url="https://a.example")
    assert again.citation_id == a.citation_id
    assert len(store) == 1


def test_accessed_date_is_set(store: MetadataStore) -> None:
    rec = store.add(source_type="web", title="A", url="https://a.example")
    assert rec.accessed_date  # ISO timestamp present
