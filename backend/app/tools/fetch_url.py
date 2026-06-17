"""``fetch_url`` tool.

Fetches a specific URL, validates it against SSRF, extracts readable text and
basic metadata (title, publish date, author) and records the source.
"""

from __future__ import annotations

from urllib.parse import urlparse

import httpx
from bs4 import BeautifulSoup
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from app.config import get_settings
from app.logging_config import get_logger
from app.models.schemas import ToolResult
from app.tools.metadata_store import MetadataStore
from app.tools.safety import UnsafeUrlError, validate_url

logger = get_logger(__name__)

_MAX_TEXT_CHARS = 8000  # keep tool output well within the model context budget

# Browser-like headers: many sites reject non-browser User-Agents with 403.
_BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}


class _TransientFetchError(Exception):
    """A retryable fetch failure (timeout, connection drop, 429 or 5xx)."""


@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=1, max=10),
    retry=retry_if_exception_type((_TransientFetchError, httpx.TransportError)),
    reraise=True,
)
def _http_get(url: str) -> httpx.Response:
    """GET ``url`` with retries on transient errors only.

    Client errors (e.g. 403/404) are not retried — retrying is pointless and
    only delays a clear error message. Transient conditions (timeouts, dropped
    connections, 429, 5xx) are retried with exponential backoff.
    """
    settings = get_settings()
    with httpx.Client(
        follow_redirects=True,
        timeout=settings.request_timeout_seconds,
        headers=_BROWSER_HEADERS,
    ) as client:
        resp = client.get(url)
    if resp.status_code == 429 or resp.status_code >= 500:
        raise _TransientFetchError(f"HTTP {resp.status_code}")
    if resp.status_code >= 400:
        # Non-retryable client error — surface the status clearly.
        raise httpx.HTTPStatusError(f"HTTP {resp.status_code}", request=resp.request, response=resp)
    return resp


def _extract(html: str) -> tuple[str, str | None, str | None, list[str]]:
    """Return (text, title, published_date, authors) parsed from HTML."""
    soup = BeautifulSoup(html, "lxml")

    for tag in soup(["script", "style", "nav", "header", "footer", "aside", "noscript"]):
        tag.decompose()

    title = soup.title.get_text(strip=True) if soup.title else None

    def meta(*names: str) -> str | None:
        for name in names:
            el = soup.find("meta", attrs={"property": name}) or soup.find(
                "meta", attrs={"name": name}
            )
            if el and el.get("content"):
                return el["content"].strip()
        return None

    if not title:
        title = meta("og:title", "twitter:title")
    published = meta("article:published_time", "datePublished", "publishdate", "date")
    author = meta("author", "article:author")
    authors = [author] if author else []

    body = soup.find("article") or soup.body or soup
    text = " ".join(body.get_text(separator=" ", strip=True).split())
    return text[:_MAX_TEXT_CHARS], title, published, authors


def make_fetch_url(store: MetadataStore):
    """Build a session-bound ``fetch_url`` callable that records sources in ``store``."""

    def fetch_url(url: str) -> dict:
        """Fetch ``url`` and return its readable text plus source metadata.

        The URL is SSRF-validated before any network call. Returns a structured
        error payload (never raises into the agent loop) if the page is
        unreachable or unsafe.
        """
        logger.info("fetch_url(%r)", url)
        try:
            safe_url = validate_url(url)
        except UnsafeUrlError as exc:
            return ToolResult(ok=False, error=str(exc)).model_dump()

        try:
            resp = _http_get(safe_url)
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            logger.warning("fetch_url got HTTP %s for %r", status, safe_url)
            return ToolResult(
                ok=False, error=f"Page returned HTTP {status} (likely blocked or missing)."
            ).model_dump()
        except Exception as exc:  # noqa: BLE001 - report, don't crash the agent loop
            logger.warning("fetch_url failed for %r: %s", safe_url, exc)
            return ToolResult(ok=False, error=f"Could not fetch page: {exc}").model_dump()

        content_type = resp.headers.get("content-type", "")
        if "html" in content_type or not content_type:
            text, title, published, authors = _extract(resp.text)
        else:
            text, title, published, authors = resp.text[:_MAX_TEXT_CHARS], None, None, []

        record = store.add(
            source_type="web",
            title=title or safe_url,
            url=safe_url,
            authors=authors,
            publisher_or_domain=urlparse(safe_url).netloc,
            published_date=published,
        )
        content = f"[{record.citation_id}] {record.title} — {safe_url}\n\n{text}"
        return ToolResult(ok=True, content=content, sources=[record]).model_dump()

    return fetch_url
