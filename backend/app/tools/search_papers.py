"""``search_papers`` tool.

Queries the arXiv API (keyless) for academic sources and records each paper in
the session metadata store. arXiv is used because it needs no API key, keeping
the platform runnable with only an LLM key.
"""

from __future__ import annotations

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

from app.config import get_settings
from app.logging_config import get_logger
from app.models.schemas import SearchHit, ToolResult
from app.tools.metadata_store import MetadataStore
from app.tools.rate_limit import RateLimiter

logger = get_logger(__name__)

_RATE_LIMITER = RateLimiter(min_interval=3.0)  # arXiv asks for >= 3s between calls
_MAX_RESULTS = 4
# Use HTTPS: the http:// endpoint now 301-redirects, and httpx does not follow
# redirects by default.
_ARXIV_API = "https://export.arxiv.org/api/query"


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10))
def _query_arxiv(query: str) -> str:
    resp = httpx.get(
        _ARXIV_API,
        params={
            "search_query": f"all:{query}",
            "start": 0,
            "max_results": _MAX_RESULTS,
            "sortBy": "relevance",
        },
        timeout=get_settings().request_timeout_seconds,
        follow_redirects=True,
    )
    resp.raise_for_status()
    return resp.text


def _parse_feed(xml: str) -> list[dict]:
    # feedparser handles the Atom feed arXiv returns.
    import feedparser

    feed = feedparser.parse(xml)
    papers: list[dict] = []
    for entry in feed.entries:
        papers.append(
            {
                "title": " ".join(entry.get("title", "").split()),
                "url": entry.get("link", ""),
                "summary": " ".join(entry.get("summary", "").split())[:300],
                "authors": [a.get("name", "") for a in entry.get("authors", [])],
                "published": entry.get("published"),  # ISO 8601 from arXiv
            }
        )
    return papers


def make_search_papers(store: MetadataStore):
    """Build a session-bound ``search_papers`` callable that records sources in ``store``."""

    def search_papers(query: str) -> dict:
        """Search arXiv for academic papers matching ``query`` with full metadata.

        Each paper is registered in the metadata store with authors and publish
        date. Returns a structured error payload rather than raising on failure.
        """
        logger.info("search_papers(%r)", query)
        _RATE_LIMITER.wait()
        try:
            xml = _query_arxiv(query)
            papers = _parse_feed(xml)
        except Exception as exc:  # noqa: BLE001 - report, don't crash the agent loop
            logger.exception("search_papers failed for %r", query)
            return ToolResult(ok=False, error=f"search_papers failed: {exc}").model_dump()

        hits: list[SearchHit] = []
        sources = []
        for p in papers:
            url = p.get("url", "")
            if not url:
                continue
            record = store.add(
                source_type="paper",
                title=p.get("title", ""),
                url=url,
                authors=p.get("authors", []),
                publisher_or_domain="arXiv",
                published_date=p.get("published"),
            )
            hits.append(
                SearchHit(
                    title=record.title,
                    url=url,
                    snippet=p.get("summary", ""),
                    citation_id=record.citation_id,
                )
            )
            sources.append(record)

        if not hits:
            return ToolResult(ok=False, error="No papers found.").model_dump()

        content_lines = [f"[{h.citation_id}] {h.title} — {h.url}\n    {h.snippet}" for h in hits]
        return ToolResult(
            ok=True, content="\n".join(content_lines), hits=hits, sources=sources
        ).model_dump()

    return search_papers
