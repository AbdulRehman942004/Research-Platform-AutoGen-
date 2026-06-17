"""``generate_pdf`` tool.

Renders the Organizer's final draft plus a formatted References section (built
from the session metadata store) into a PDF using reportlab, and returns the
saved file path. The references are built from structured metadata, never
re-derived from conversation text.
"""

from __future__ import annotations

import html
import re
from pathlib import Path

from reportlab.lib.enums import TA_JUSTIFY
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    ListFlowable,
    ListItem,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
)

from app.config import get_settings
from app.logging_config import get_logger
from app.models.schemas import SourceMetadata
from app.tools.metadata_store import MetadataStore

logger = get_logger(__name__)


def _styles():
    styles = getSampleStyleSheet()
    styles.add(
        ParagraphStyle(
            name="Body", parent=styles["BodyText"], alignment=TA_JUSTIFY, spaceAfter=8, leading=15
        )
    )
    styles.add(ParagraphStyle(name="RefItem", parent=styles["BodyText"], fontSize=9, leading=12))
    return styles


def _format_reference(src: SourceMetadata) -> str:
    """Format one source as an HTML-ish reference line for reportlab Paragraph."""
    authors = ", ".join(src.authors) if src.authors else ""
    parts: list[str] = []
    if authors:
        parts.append(html.escape(authors) + ".")
    parts.append(f"<b>{html.escape(src.title)}</b>.")
    if src.publisher_or_domain:
        parts.append(html.escape(src.publisher_or_domain) + ".")
    if src.published_date:
        parts.append(f"Published: {html.escape(src.published_date)}.")
    parts.append(f"Accessed: {html.escape(src.accessed_date)}.")
    url = html.escape(src.url)
    parts.append(f'<link href="{url}"><font color="blue">{url}</font></link>')
    return f"[{src.citation_id}] " + " ".join(parts)


def _content_to_paragraphs(content: str, styles) -> list:
    """Convert a markdown-ish draft into reportlab flowables (headings + paragraphs)."""
    flow = []
    for block in content.split("\n"):
        line = block.strip()
        if not line:
            flow.append(Spacer(1, 4))
            continue
        # Heading levels via markdown #.
        heading = re.match(r"^(#{1,3})\s+(.*)$", line)
        if heading:
            level = len(heading.group(1))
            text = html.escape(heading.group(2))
            flow.append(Spacer(1, 6))
            flow.append(Paragraph(text, styles[f"Heading{min(level, 3)}"]))
            continue
        # Inline bold (**x**) -> reportlab <b>.
        text = html.escape(line)
        text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
        flow.append(Paragraph(text, styles["Body"]))
    return flow


def make_generate_pdf(store: MetadataStore, session_id: str):
    """Build a session-bound ``generate_pdf`` callable using ``store`` for references."""

    def generate_pdf(content: str, title: str = "Research Report") -> str:
        """Render ``content`` + a References section into a PDF and return its path.

        References are built from the session metadata store (every recorded
        source), so citation markers ``[n]`` in the body line up with the list.
        """
        settings = get_settings()
        out_path: Path = settings.reports_path / f"{session_id}.pdf"
        styles = _styles()

        doc = SimpleDocTemplate(
            str(out_path),
            pagesize=LETTER,
            leftMargin=0.9 * inch,
            rightMargin=0.9 * inch,
            topMargin=0.9 * inch,
            bottomMargin=0.9 * inch,
            title=title,
        )

        flow = [Paragraph(html.escape(title), styles["Title"]), Spacer(1, 12)]
        flow += _content_to_paragraphs(content, styles)

        sources = store.all()
        flow.append(Spacer(1, 18))
        flow.append(Paragraph("References", styles["Heading1"]))
        if sources:
            items = [
                ListItem(Paragraph(_format_reference(s), styles["RefItem"]), leftIndent=6)
                for s in sources
            ]
            flow.append(ListFlowable(items, bulletType="bullet", start="circle"))
        else:
            flow.append(Paragraph("No sources were recorded for this report.", styles["Body"]))

        doc.build(flow)
        logger.info("Generated PDF %s (%d sources)", out_path, len(sources))
        return str(out_path)

    return generate_pdf
