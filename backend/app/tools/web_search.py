"""``web_search`` tool.

Searches the general web and registers every hit in the session metadata store.
Uses Tavily when ``TAVILY_API_KEY`` is configured, otherwise falls back to the
keyless DuckDuckGo backend so the platform runs with only an LLM key.
"""

from __future__ import annotations

from urllib.parse import urlparse

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

from app.config import get_settings
from app.logging_config import get_logger
from app.models.schemas import SearchHit, ToolResult
from app.tools.metadata_store import MetadataStore
from app.tools.rate_limit import RateLimiter

logger = get_logger(__name__)

_RATE_LIMITER = RateLimiter(min_interval=1.0)
_MAX_RESULTS = 4
_SNIPPET_CHARS = 240  # cap snippet length to keep tool output small


def _domain(url: str) -> str:
    return urlparse(url).netloc or None  # type: ignore[return-value]


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10))
def _tavily_search(query: str, api_key: str) -> list[dict]:
    resp = httpx.post(
        "https://api.tavily.com/search",
        json={
            "api_key": api_key,
            "query": query,
            "max_results": _MAX_RESULTS,
            "search_depth": "basic",
        },
        timeout=get_settings().request_timeout_seconds,
    )
    resp.raise_for_status()
    data = resp.json()
    return [
        {
            "title": r.get("title", ""),
            "url": r.get("url", ""),
            "snippet": r.get("content", ""),
        }
        for r in data.get("results", [])
    ]


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10))
def _duckduckgo_search(query: str) -> list[dict]:
    # Imported lazily so the dependency is only needed for the fallback path.
    # The package was renamed duckduckgo_search -> ddgs; support both.
    try:
        from ddgs import DDGS
    except ImportError:  # pragma: no cover - older installs
        from duckduckgo_search import DDGS

    results: list[dict] = []
    with DDGS() as ddgs:
        for r in ddgs.text(query, max_results=_MAX_RESULTS):
            results.append(
                {
                    "title": r.get("title", ""),
                    "url": r.get("href", ""),
                    "snippet": r.get("body", ""),
                }
            )
    return results


def make_web_search(store: MetadataStore):
    """Build a session-bound ``web_search`` callable that records sources in ``store``."""

    def web_search(query: str) -> dict:
        """Search the web for ``query`` and return results plus source metadata.

        Each hit is registered in the metadata store and gets a citation id the
        agents can reference as ``[n]``. Returns a structured error payload
        rather than raising if the provider is unavailable.
        """
        settings = get_settings()
        logger.info("web_search(%r)", query)
        _RATE_LIMITER.wait()
        try:
            if settings.tavily_api_key:
                raw = _tavily_search(query, settings.tavily_api_key)
            else:
                raw = _duckduckgo_search(query)
        except Exception as exc:  # noqa: BLE001 - report, don't crash the agent loop
            logger.exception("web_search failed for %r", query)
            return ToolResult(ok=False, error=f"web_search failed: {exc}").model_dump()

        hits: list[SearchHit] = []
        sources = []
        for r in raw:
            url = r.get("url", "")
            if not url:
                continue
            record = store.add(
                source_type="web",
                title=r.get("title", ""),
                url=url,
                publisher_or_domain=_domain(url),
            )
            hits.append(
                SearchHit(
                    title=record.title,
                    url=url,
                    snippet=r.get("snippet", ""),
                    citation_id=record.citation_id,
                )
            )
            sources.append(record)

        if not hits:
            return ToolResult(ok=False, error="No results found.").model_dump()

        content_lines = [
            f"[{h.citation_id}] {h.title} — {h.url}\n    {h.snippet[:_SNIPPET_CHARS]}" for h in hits
        ]
        return ToolResult(
            ok=True,
            content="\n".join(content_lines),
            hits=hits,
            sources=sources,
        ).model_dump()

    return web_search
