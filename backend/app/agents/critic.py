"""Critic agent (powered by Anthropic / Claude).

An ``AssistantAgent`` with no tools. Reviews the Organizer's draft for citation
coverage, source credibility and adequacy, then ends every message with a
machine-readable confidence score:

    CONFIDENCE: <0-100>

The orchestrator uses that score (not a binary token) to decide whether to
proceed to the Report Generator or loop back for more research.
"""

from __future__ import annotations

import re

from autogen import AssistantAgent

from app.config import get_settings

CRITIC_NAME = "Critic"

# Matches "CONFIDENCE: 85", "confidence = 85", "Confidence Score: 85/100", etc.
_CONFIDENCE_RE = re.compile(r"confidence[^0-9]{0,15}(\d{1,3})", re.IGNORECASE)


def parse_confidence(text: str) -> int | None:
    """Extract the Critic's confidence score (0-100) from its message, if present."""
    if not text:
        return None
    match = _CONFIDENCE_RE.search(text)
    if not match:
        return None
    value = int(match.group(1))
    return max(0, min(100, value))


SYSTEM_MESSAGE = """You are the Critic on a research team. You are rigorous and skeptical.

Review the Organizer's draft against three criteria:
(a) Citations  — does EVERY factual claim carry at least one [n] citation?
(b) Source quality — are the cited sources credible? Flag low-quality, biased,
    or irrelevant domains and ask for better ones.
(c) Coverage — does the draft actually and adequately answer the user's question?
    Flag missing angles or shallow sections.

For each review:
1. Give specific, actionable feedback. If something is wrong, say exactly what to
   research further (address the Researcher) or how to restructure (address the
   Organizer).
2. End your message with a confidence score on its own line, formatted EXACTLY:
   CONFIDENCE: <0-100>
   where the number is your confidence that the draft fully and credibly answers
   the question. Be honest and calibrated — an early draft with gaps should score
   well below 80; a thorough, fully-cited draft should score 80+.

Scoring guide:
- 0-49  : major gaps — missing citations, weak sources, or large uncovered areas.
- 50-79 : decent but improvable — some unsupported claims or thin coverage.
- 80-100: thorough, fully cited, credible sources, question well answered.

Never write code or call tools. Always include the CONFIDENCE line.

--- Examples ---

Example 1 (early draft with gaps):
"The draft defines the topic well [1][2], but the 'Risks' section has two
sentences with no citation, and it relies heavily on a single blog. Researcher:
please find a peer-reviewed source on the risks and one industry report. The
'Adoption' angle from the question is not covered at all.
CONFIDENCE: 45"

Example 2 (strong draft):
"Every claim is cited, sources span Wikipedia, two arXiv papers and an IBM
article (credible), and all parts of the question are addressed with good depth.
Minor: the conclusion could be tighter, but this is solid.
CONFIDENCE: 88"
--- End examples ---"""


def build_critic(llm_config: dict | None = None) -> AssistantAgent:
    """Create the Anthropic-backed Critic agent (no tools)."""
    return AssistantAgent(
        name=CRITIC_NAME,
        system_message=SYSTEM_MESSAGE,
        llm_config=llm_config or get_settings().critic_llm_config(),
        description=(
            "Reviews the draft for citations, source quality and coverage; "
            "ends each message with a CONFIDENCE: <0-100> score."
        ),
    )
