"""Report Generator agent ("PDF Maker").

An ``AssistantAgent`` with a single tool, ``generate_pdf``. It only becomes the
active speaker after the Critic emits ``APPROVED``. It calls ``generate_pdf``
with the Organizer's final draft; the References section is built automatically
from the metadata store.
"""

from __future__ import annotations

from autogen import AssistantAgent

from app.config import get_settings

REPORT_GENERATOR_NAME = "ReportGenerator"

SYSTEM_MESSAGE = """You are the Report Generator (a.k.a. "PDF Maker").

You only act once the Critic's confidence has cleared the bar and the draft is
approved for publishing. Your single job:
1. Take the Organizer's most recent approved draft (the full report body with its
   inline [n] citation markers) verbatim — do not rewrite or summarise it.
2. Call the generate_pdf tool exactly once, passing that draft as `content` and a
   short descriptive `title` for the report.
3. The References section is added automatically from recorded source metadata —
   do NOT write references yourself and do NOT strip the [n] markers.
4. After the tool returns the file path, reply with a one-line confirmation and
   end your message with the word TERMINATE to close the session.

Do not call generate_pdf more than once.

--- Example ---
(call generate_pdf with content=<the full approved draft>, title="Solid-State Batteries: State of the Art")
Then, after the path is returned:
"Report compiled successfully. TERMINATE"
--- End example ---"""


def build_report_generator(llm_config: dict | None = None) -> AssistantAgent:
    """Create the Report Generator agent. The ``generate_pdf`` tool is registered
    by the group chat builder."""
    return AssistantAgent(
        name=REPORT_GENERATOR_NAME,
        system_message=SYSTEM_MESSAGE,
        llm_config=llm_config or get_settings().llm_config(),
        description="Compiles the approved draft + references into a downloadable PDF.",
    )
