"""Clarifier — a lightweight pre-research human-in-the-loop step.

Before the research team starts, the Clarifier judges whether the user's
question is too broad or ambiguous to research well. If so, it returns one or
two focused clarifying questions for the user to answer; otherwise it signals
that research can proceed immediately. This runs as a single OpenAI call outside
the GroupChat so it can pause cleanly for human input.
"""

from __future__ import annotations

import json

from openai import OpenAI

from app.config import get_settings
from app.logging_config import get_logger

logger = get_logger(__name__)

_SYSTEM = """You triage research questions before a research team begins work.

Decide whether the question is specific enough to research well, or whether it is
too broad / ambiguous and would benefit from 1-2 clarifying questions to the user
(e.g. unclear scope, timeframe, region, audience, or which aspect they care about).

Return STRICT JSON only, no prose, in this schema:
{"needs_clarification": bool, "questions": [string, ...], "reason": string}

Rules:
- Ask clarifying questions ONLY when they would materially change the research.
  A reasonably specific question needs none -> {"needs_clarification": false, ...}.
- Never ask more than 2 questions. Keep them short and concrete.

--- Examples ---
Q: "Tell me about AI."
{"needs_clarification": true, "questions": ["Which aspect of AI — e.g. technical methods, business impact, or safety/ethics?", "Any particular timeframe or industry you care about?"], "reason": "Far too broad."}

Q: "What are the leading solid-state battery approaches targeting EVs in 2025?"
{"needs_clarification": false, "questions": [], "reason": "Specific scope, domain and timeframe."}

Q: "How does it work?"
{"needs_clarification": true, "questions": ["What is 'it' — which technology, product, or concept do you want explained?"], "reason": "Missing subject."}
--- End examples ---"""


def assess_question(question: str) -> dict:
    """Return a clarification decision dict for the given question.

    On any error, fails open (proceed without clarification) so a flaky triage
    call never blocks a research run.
    """
    settings = get_settings()
    try:
        client = OpenAI(api_key=settings.openai_api_key, base_url=settings.llm_base_url)
        resp = client.chat.completions.create(
            model=settings.llm_model,
            temperature=0,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": _SYSTEM},
                {"role": "user", "content": question},
            ],
        )
        data = json.loads(resp.choices[0].message.content or "{}")
        return {
            "needs_clarification": bool(data.get("needs_clarification")),
            "questions": [str(q) for q in (data.get("questions") or [])][:2],
            "reason": str(data.get("reason", "")),
        }
    except Exception:  # noqa: BLE001 - never block research on a triage failure
        logger.exception("Clarifier assessment failed; proceeding without clarification")
        return {"needs_clarification": False, "questions": [], "reason": ""}
