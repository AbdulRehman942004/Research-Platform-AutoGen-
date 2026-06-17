"""Tests for the websocket message classifier that cleans AG2 message quirks."""

from __future__ import annotations

from app.api.session_store import classify_message


def test_tool_call_with_args() -> None:
    raw = {
        "role": "assistant",
        "content": "None",  # AG2 stringifies empty tool-call content
        "tool_calls": [
            {
                "type": "function",
                "function": {"name": "web_search", "arguments": '{"query": "battery recycling"}'},
            }
        ],
    }
    assert classify_message(raw) == ("tool_call", "web_search(battery recycling)")


def test_tool_result_lists_sources() -> None:
    raw = {
        "role": "tool",
        "content": (
            "{'ok': True, 'error': None, 'content': '...', "
            "'sources': [{'citation_id': 1, 'title': 'A Paper'}, "
            "{'citation_id': 2, 'title': 'B Site'}]}"
        ),
    }
    msg_type, content = classify_message(raw)
    assert msg_type == "tool_result"
    assert content.startswith("Found 2 sources:")
    assert "1. A Paper" in content
    assert "2. B Site" in content


def test_multi_tool_responses_each_summarised() -> None:
    raw = {
        "role": "tool",
        "content": "ignored-combined-blob",
        "tool_responses": [
            {
                "role": "tool",
                "content": "{'ok': True, 'sources': [{'citation_id': 1, 'title': 'A'}]}",
            },
            {"role": "tool", "content": "{'ok': False, 'error': 'rate limited'}"},
        ],
    }
    msg_type, content = classify_message(raw)
    assert msg_type == "tool_result"
    assert "Found 1 source:" in content
    assert "⚠️ rate limited" in content


def test_tool_error_surfaced() -> None:
    raw = {"role": "tool", "content": "{'ok': False, 'error': 'boom', 'content': ''}"}
    assert classify_message(raw) == ("tool_result", "⚠️ boom")


def test_generate_pdf_path_summarised() -> None:
    raw = {"role": "tool", "content": "/home/x/reports/abc.pdf"}
    assert classify_message(raw) == ("tool_result", "✅ PDF report generated.")


def test_plain_message_passthrough() -> None:
    assert classify_message({"role": "assistant", "content": "Hello"}) == ("message", "Hello")


def test_literal_none_dropped() -> None:
    assert classify_message({"role": "assistant", "content": "None"}) is None
