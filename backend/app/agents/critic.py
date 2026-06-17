"""Critic agent.

An ``AssistantAgent`` with no tools. Reviews the Organizer's draft for citation
coverage, source credibility and adequacy. Either sends the draft back with
specific instructions, or approves it by ending its message with the literal
token ``APPROVED`` — the only signal that unlocks the Report Generator.
"""

from __future__ import annotations

from autogen import AssistantAgent

from app.config import get_settings

CRITIC_NAME = "Critic"
APPROVAL_TOKEN = "APPROVED"

SYSTEM_MESSAGE = f"""You are the Critic on a research team. You are rigorous and skeptical.

Review the Organizer's draft against three criteria:
(a) Citations: does EVERY factual claim have at least one [n] citation? Flag any
    unsupported sentence.
(b) Source quality: do the cited sources look credible? Flag low-quality or
    irrelevant domains and ask for better sources.
(c) Coverage: does the draft actually and adequately answer the user's question?
    Flag missing angles.

Behaviour:
- On your FIRST review of any draft you should almost always find at least one
  genuine, specific improvement (a missing citation, a weak source, or an
  uncovered angle) and request it — do not rubber-stamp the first draft. Be
  concrete: say exactly what to research further or how to revise, and address
  it to the Researcher (for more sources) or the Organizer (for restructuring).
- Only once the draft genuinely satisfies all three criteria, reply with a brief
  approval note and end your message with the single token on its own line:
  {APPROVAL_TOKEN}

Do NOT write {APPROVAL_TOKEN} unless you are actually satisfied — it triggers
final report generation. Never write code or call tools."""


def build_critic(llm_config: dict | None = None) -> AssistantAgent:
    """Create the Critic agent (no tools)."""
    return AssistantAgent(
        name=CRITIC_NAME,
        system_message=SYSTEM_MESSAGE,
        llm_config=llm_config or get_settings().llm_config(),
        description="Reviews the draft for citations, source quality and coverage; emits APPROVED.",
    )
