"""Integration test for the speaker-selection loop.

Drives the real ``build_speaker_selection`` routing function with synthetic
GroupChat message states to confirm the pipeline order, the tool-execution
routing, and the confidence-gated revision loop (Report Generator stays
unreachable until the Critic's confidence clears the threshold or the loop cap
is hit) — all without calling an LLM.
"""

from __future__ import annotations

from types import SimpleNamespace

from app.agents.critic import CRITIC_NAME, parse_confidence
from app.agents.group_chat import ADMIN_NAME, build_speaker_selection
from app.agents.organizer import ORGANIZER_NAME
from app.agents.report_generator import REPORT_GENERATOR_NAME
from app.agents.researcher import RESEARCHER_NAME
from app.config import get_settings


def _agents() -> dict:
    """Lightweight stand-ins; the selector only uses identity and `.name`."""
    return {
        name: SimpleNamespace(name=name)
        for name in (
            ADMIN_NAME,
            RESEARCHER_NAME,
            ORGANIZER_NAME,
            CRITIC_NAME,
            REPORT_GENERATOR_NAME,
        )
    }


def _chat(messages: list[dict]):
    return SimpleNamespace(messages=messages)


def test_full_pipeline_routing() -> None:
    agents = _agents()
    select = build_speaker_selection(agents)
    admin, researcher, org, critic, report = (
        agents[ADMIN_NAME],
        agents[RESEARCHER_NAME],
        agents[ORGANIZER_NAME],
        agents[CRITIC_NAME],
        agents[REPORT_GENERATOR_NAME],
    )

    # Admin injects the question -> Researcher.
    assert select(admin, _chat([{"role": "user", "content": "Q?"}])) is researcher

    # Researcher emits a tool call -> Admin executes it.
    tool_call_msg = {
        "role": "assistant",
        "content": "",
        "tool_calls": [{"type": "function", "function": {"name": "web_search"}}],
    }
    assert select(researcher, _chat([tool_call_msg])) is admin

    # Admin returns the tool result -> back to the Researcher.
    tool_result_msg = {"role": "tool", "content": "[1] Source"}
    assert select(admin, _chat([tool_call_msg, tool_result_msg])) is researcher

    # Researcher finishes -> Organizer.
    assert select(researcher, _chat([{"role": "assistant", "content": "RESEARCH COMPLETE"}])) is org

    # Organizer drafts -> Critic.
    assert select(org, _chat([{"role": "assistant", "content": "DRAFT READY"}])) is critic

    # Critic low confidence -> loops back to Researcher (NOT the Report Generator).
    revise = select(
        critic, _chat([{"role": "assistant", "content": "Add a source. CONFIDENCE: 40"}])
    )
    assert revise is researcher

    # Critic high confidence (>= threshold) -> Report Generator becomes reachable.
    approved = select(
        critic, _chat([{"role": "assistant", "content": "Looks solid. CONFIDENCE: 88"}])
    )
    assert approved is report


def test_confidence_parsing() -> None:
    assert parse_confidence("CONFIDENCE: 85") == 85
    assert parse_confidence("Confidence Score: 42/100") == 42
    assert parse_confidence("confidence = 100") == 100
    assert parse_confidence("no score here") is None
    assert parse_confidence("CONFIDENCE: 250") == 100  # clamped


def test_loop_cap_forces_completion() -> None:
    """After max_critic_loops low-confidence reviews, routing proceeds to report."""
    agents = _agents()
    select = build_speaker_selection(agents)
    critic, researcher, report = (
        agents[CRITIC_NAME],
        agents[RESEARCHER_NAME],
        agents[REPORT_GENERATOR_NAME],
    )
    max_loops = get_settings().max_critic_loops
    low = _chat([{"role": "assistant", "content": "Still gaps. CONFIDENCE: 10"}])
    # The first (max_loops - 1) low reviews loop back; the last hits the cap.
    for _ in range(max_loops - 1):
        assert select(critic, low) is researcher
    assert select(critic, low) is report


def test_generate_pdf_result_routes_to_report_generator() -> None:
    agents = _agents()
    select = build_speaker_selection(agents)
    admin, report = agents[ADMIN_NAME], agents[REPORT_GENERATOR_NAME]

    pdf_call = {
        "role": "assistant",
        "content": "",
        "tool_calls": [{"type": "function", "function": {"name": "generate_pdf"}}],
    }
    pdf_result = {"role": "tool", "content": "/path/report.pdf"}
    # After the PDF tool executes via Admin, control returns to the Report Generator.
    assert select(admin, _chat([pdf_call, pdf_result])) is report


def test_report_generator_unreachable_below_threshold() -> None:
    """Low-confidence reviews under the loop cap never select the Report Generator."""
    agents = _agents()
    critic, report = agents[CRITIC_NAME], agents[REPORT_GENERATOR_NAME]

    for content in ["needs more sources CONFIDENCE: 30", "thin CONFIDENCE: 55", "CONFIDENCE: 79"]:
        select = build_speaker_selection(agents)  # fresh loop counter each time
        assert select(critic, _chat([{"role": "assistant", "content": content}])) is not report
