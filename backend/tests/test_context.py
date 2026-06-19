"""Tests for the tool-pairing-aware context repair transform."""

from __future__ import annotations

from app.agents.context import ToolPairRepair


def _roles(messages):
    return [m["role"] for m in messages]


def test_drops_orphaned_tool_message() -> None:
    # A 'tool' message whose parent tool_calls assistant was truncated away.
    messages = [
        {"role": "user", "content": "task"},
        {"role": "tool", "content": "orphan result"},
        {"role": "assistant", "content": "summary"},
    ]
    out = ToolPairRepair().apply_transform(messages)
    assert _roles(out) == ["user", "assistant"]


def test_keeps_valid_tool_pair() -> None:
    messages = [
        {"role": "user", "content": "task"},
        {"role": "assistant", "content": "", "tool_calls": [{"id": "1", "type": "function"}]},
        {"role": "tool", "content": "result", "tool_call_id": "1"},
        {"role": "assistant", "content": "answer"},
    ]
    out = ToolPairRepair().apply_transform(messages)
    assert out == messages  # nothing dropped


def test_drops_dangling_tool_call() -> None:
    # Assistant requests a tool but the response was truncated away (last msg).
    messages = [
        {"role": "user", "content": "task"},
        {"role": "assistant", "content": "", "tool_calls": [{"id": "1", "type": "function"}]},
    ]
    out = ToolPairRepair().apply_transform(messages)
    assert _roles(out) == ["user"]


def test_cascade_drop() -> None:
    # Orphan tool removed -> its (now answer-less) tool_calls assistant also removed.
    messages = [
        {"role": "user", "content": "task"},
        {"role": "tool", "content": "orphan"},  # dropped (no parent)
        {"role": "assistant", "content": "", "tool_calls": [{"id": "1", "type": "function"}]},
        {"role": "tool", "content": "ok", "tool_call_id": "1"},
        {"role": "assistant", "content": "done"},
    ]
    out = ToolPairRepair().apply_transform(messages)
    assert _roles(out) == ["user", "assistant", "tool", "assistant"]
