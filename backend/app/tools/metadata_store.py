"""Per-session metadata store.

A single shared, append-only list of :class:`SourceMetadata`. Every retrieval
tool registers its sources here and gets back a sequential ``citation_id`` so
inline markers (``[1]``, ``[2]`` ...) line up with the final References section.

The store is thread-safe because the AG2 group chat runs in a worker thread
while tools may be touched from elsewhere.
"""

from __future__ import annotations

import threading

from app.logging_config import get_logger
from app.models.schemas import SourceMetadata

logger = get_logger(__name__)


class MetadataStore:
    """Thread-safe, append-only collection of sources for one research session."""

    def __init__(self) -> None:
        self._sources: list[SourceMetadata] = []
        self._lock = threading.Lock()

    def add(
        self,
        *,
        source_type: str,
        title: str,
        url: str,
        authors: list[str] | None = None,
        publisher_or_domain: str | None = None,
        published_date: str | None = None,
    ) -> SourceMetadata:
        """Register a source and return it with an assigned ``citation_id``.

        If the same URL was already registered, the existing record is returned
        so a fact cited twice keeps one stable citation id.
        """
        with self._lock:
            for existing in self._sources:
                if existing.url == url and url:
                    return existing
            citation_id = len(self._sources) + 1
            record = SourceMetadata(
                source_type=source_type,  # type: ignore[arg-type]
                title=title or url or "Untitled source",
                authors=authors or [],
                url=url,
                publisher_or_domain=publisher_or_domain,
                published_date=published_date,
                accessed_date=SourceMetadata.now_iso(),
                citation_id=citation_id,
            )
            self._sources.append(record)
            logger.info("metadata[+] [%d] %s (%s)", citation_id, record.title, record.url)
            return record

    def all(self) -> list[SourceMetadata]:
        """Return a snapshot copy of all registered sources, ordered by citation id."""
        with self._lock:
            return list(self._sources)

    def __len__(self) -> int:
        with self._lock:
            return len(self._sources)
