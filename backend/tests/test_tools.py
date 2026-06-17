"""Unit tests for the retrieval and PDF tools, with external calls mocked."""

from __future__ import annotations

from pathlib import Path

import app.tools.fetch_url as fetch_mod
import app.tools.search_papers as papers_mod
import app.tools.web_search as web_mod
from app.models.schemas import ToolResult
from app.tools.fetch_url import make_fetch_url
from app.tools.generate_pdf import make_generate_pdf
from app.tools.metadata_store import MetadataStore
from app.tools.search_papers import make_search_papers
from app.tools.web_search import make_web_search


def test_web_search_records_metadata(monkeypatch, store: MetadataStore) -> None:
    fake = [
        {"title": "Result One", "url": "https://one.example", "snippet": "snippet one"},
        {"title": "Result Two", "url": "https://two.example", "snippet": "snippet two"},
    ]
    monkeypatch.setattr(web_mod, "_duckduckgo_search", lambda q: fake)
    monkeypatch.setattr(web_mod, "_RATE_LIMITER", type("N", (), {"wait": lambda self: None})())

    result = ToolResult(**make_web_search(store)("anything"))
    assert result.ok
    assert len(result.hits) == 2
    assert len(store) == 2
    assert result.hits[0].citation_id == 1
    assert "[1]" in result.content


def test_web_search_handles_failure(monkeypatch, store: MetadataStore) -> None:
    def boom(_q):
        raise RuntimeError("provider down")

    monkeypatch.setattr(web_mod, "_duckduckgo_search", boom)
    monkeypatch.setattr(web_mod, "_RATE_LIMITER", type("N", (), {"wait": lambda self: None})())

    result = ToolResult(**make_web_search(store)("anything"))
    assert not result.ok
    assert "provider down" in (result.error or "")


def test_fetch_url_extracts_and_records(monkeypatch, store: MetadataStore) -> None:
    html = """
    <html><head><title>Sample Page</title>
    <meta name="author" content="Jane Doe">
    <meta property="article:published_time" content="2024-01-02">
    </head><body><article><p>The quick brown fox.</p></article></body></html>
    """

    class FakeResp:
        headers = {"content-type": "text/html"}
        text = html

    monkeypatch.setattr(fetch_mod, "validate_url", lambda u: u)
    monkeypatch.setattr(fetch_mod, "_http_get", lambda u: FakeResp())

    result = ToolResult(**make_fetch_url(store)("https://sample.example/post"))
    assert result.ok
    assert "quick brown fox" in result.content
    assert len(store) == 1
    src = store.all()[0]
    assert src.title == "Sample Page"
    assert src.authors == ["Jane Doe"]
    assert src.published_date == "2024-01-02"


def test_fetch_url_blocks_unsafe(store: MetadataStore) -> None:
    result = ToolResult(**make_fetch_url(store)("http://127.0.0.1/secret"))
    assert not result.ok
    assert len(store) == 0


ARXIV_XML = """<?xml version="1.0"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <entry>
    <title>Deep Learning for Widgets</title>
    <link href="http://arxiv.org/abs/1234.5678"/>
    <summary>We study widgets.</summary>
    <published>2023-05-01T00:00:00Z</published>
    <author><name>Ada Lovelace</name></author>
  </entry>
</feed>
"""


def test_search_papers_records_metadata(monkeypatch, store: MetadataStore) -> None:
    monkeypatch.setattr(papers_mod, "_query_arxiv", lambda q: ARXIV_XML)
    monkeypatch.setattr(papers_mod, "_RATE_LIMITER", type("N", (), {"wait": lambda self: None})())

    result = ToolResult(**make_search_papers(store)("widgets"))
    assert result.ok
    assert len(store) == 1
    src = store.all()[0]
    assert src.source_type == "paper"
    assert src.authors == ["Ada Lovelace"]
    assert src.publisher_or_domain == "arXiv"


def test_generate_pdf_creates_file(store: MetadataStore) -> None:
    store.add(source_type="web", title="Cited Source", url="https://cited.example")
    path = Path(
        make_generate_pdf(store, "test-session")(
            "## Findings\nThe sky is blue [1].", title="Test Report"
        )
    )
    assert path.exists()
    assert path.suffix == ".pdf"
    assert path.stat().st_size > 0
    path.unlink(missing_ok=True)
