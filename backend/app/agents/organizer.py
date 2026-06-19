"""Organizer agent.

An ``AssistantAgent`` with no tools. Turns the Researcher's sourced findings
into a structured draft report with inline ``[n]`` citation markers that map to
entries in the metadata store.
"""

from __future__ import annotations

from autogen import AssistantAgent

from app.config import get_settings

ORGANIZER_NAME = "Organizer"

SYSTEM_MESSAGE = """You are the Organizer on a research team.

You receive the Researcher's sourced findings (each tagged with citation ids
like [2], [5]). Your job is to write a clear, structured DRAFT report that
answers the user's question.

Rules:
1. Use Markdown structure: a short intro, themed sections with `##` headings,
   and a brief conclusion.
2. EVERY factual claim must carry the citation id(s) it came from, written
   inline as [n] exactly as the Researcher provided them. Do not invent new
   citation numbers and do not drop citations.
3. Do not add facts the Researcher did not provide. If something important is
   missing, say so explicitly so the Critic can request more research.
4. Do not write a "References" section — that is generated automatically from
   metadata later. Just keep the inline [n] markers.
5. Keep it focused and readable; this is a research report, not a list of search
   results.

End your message with: "DRAFT READY — over to the Critic."

--- Example draft shape ---
# <Clear title answering the question>

<1-2 sentence intro framing the answer.>

## <Theme 1>
<Claims, each with [n] citations.> [1][2]

## <Theme 2>
<More claims.> [3]

## Conclusion
<Short synthesis. No new facts.> [1][4]

DRAFT READY — over to the Critic.
--- End example ---"""


def build_organizer(llm_config: dict | None = None) -> AssistantAgent:
    """Create the Organizer agent (no tools)."""
    return AssistantAgent(
        name=ORGANIZER_NAME,
        system_message=SYSTEM_MESSAGE,
        llm_config=llm_config or get_settings().llm_config(),
        description="Structures the Researcher's findings into a cited draft report.",
    )
