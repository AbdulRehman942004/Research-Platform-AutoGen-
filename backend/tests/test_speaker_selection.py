"""Integration test for the speaker-selection loop.

Drives the real ``build_speaker_selection`` routing function with synthetic
GroupChat message states to confirm the pipeline order, the tool-execution
routing, and that the Report Generator is unreachable until the Critic emits
``APPROVED`` — all without calling an LLM.
"""

from __future__ import annotations

from types import SimpleNamespace

from app.agents.critic import APPROVAL_TOKEN, CRITIC_NAME
from app.agents.group_chat import ADMIN_NAME, build_speaker_selection
from app.agents.organizer import ORGANIZER_NAME
from app.agents.report_generator import REPORT_GENERATOR_NAME
from app.agents.researcher import RESEARCHER_NAME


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

    # Critic without approval -> loops back to Researcher (NOT the Report Generator).
    revise = select(critic, _chat([{"role": "assistant", "content": "Please add a source."}]))
    assert revise is researcher

    # Critic approves -> Report Generator becomes reachable.
    approved = select(
        critic, _chat([{"role": "assistant", "content": f"Looks good. {APPROVAL_TOKEN}"}])
    )
    assert approved is report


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


def test_report_generator_unreachable_before_approval() -> None:
    """Across all non-approval critic messages, RG is never selected."""
    agents = _agents()
    select = build_speaker_selection(agents)
    critic, report = agents[CRITIC_NAME], agents[REPORT_GENERATOR_NAME]

    for content in ["needs more sources", "coverage is thin", "citation [2] missing"]:
        assert select(critic, _chat([{"role": "assistant", "content": content}])) is not report
