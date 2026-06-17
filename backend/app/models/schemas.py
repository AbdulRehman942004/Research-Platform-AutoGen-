"""Pydantic models shared across tools, agents, the API and the websocket.

Every structured payload in the system is one of these models rather than a
raw dict, so the contract between layers is explicit and validated.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field

# --------------------------------------------------------------------------- #
# Source metadata (the traceability backbone)
# --------------------------------------------------------------------------- #


class SourceMetadata(BaseModel):
    """A single citable source.

    Appended to the per-session metadata store by every retrieval tool before
    content is returned to an agent. The Report Generator reads these directly
    to build the References section — it never re-derives metadata from text.
    """

    source_type: Literal["web", "paper", "other"]
    title: str
    authors: list[str] = Field(default_factory=list)
    url: str
    publisher_or_domain: str | None = None
    published_date: str | None = None  # ISO 8601, None if unknown
    accessed_date: str  # ISO 8601, set at fetch time
    citation_id: int  # sequential, used for [1], [2]... markers

    @staticmethod
    def now_iso() -> str:
        """Return the current UTC time as an ISO 8601 string."""
        return datetime.now(timezone.utc).isoformat()


# --------------------------------------------------------------------------- #
# Tool return payloads
# --------------------------------------------------------------------------- #


class SearchHit(BaseModel):
    """One result from ``web_search`` or ``search_papers``."""

    title: str
    url: str
    snippet: str = ""
    citation_id: int


class ToolResult(BaseModel):
    """Generic structured return for retrieval tools.

    ``ok=False`` signals a recoverable error (unreachable source, rate limit)
    that the agent can react to without the whole run crashing.
    """

    ok: bool = True
    error: str | None = None
    content: str = ""
    hits: list[SearchHit] = Field(default_factory=list)
    sources: list[SourceMetadata] = Field(default_factory=list)


# --------------------------------------------------------------------------- #
# API request / response models
# --------------------------------------------------------------------------- #


class ResearchRequest(BaseModel):
    """Body for ``POST /research``."""

    question: str = Field(min_length=3, max_length=2000)


class ResearchResponse(BaseModel):
    """Response for ``POST /research``."""

    session_id: str
    status: str


class StatusResponse(BaseModel):
    """Response for ``GET /status/{session_id}``."""

    session_id: str
    status: str
    report_ready: bool
    error: str | None = None


# --------------------------------------------------------------------------- #
# Websocket message
# --------------------------------------------------------------------------- #


class AgentMessage(BaseModel):
    """One streamed event pushed to the frontend over the websocket.

    ``type`` drives how the frontend renders it:
    - ``message``      : a normal chat bubble from an agent.
    - ``thinking``     : the named agent is composing a reply (typing dots).
    - ``tool_running`` : a tool is currently executing (spinner).
    - ``tool_call``    : an agent requested a tool (shown as a tool card).
    - ``tool_result``  : a tool returned (shown as a compact result card).
    - ``status``       : a system notice.
    - ``error`` / ``done`` : terminal events.
    """

    type: Literal[
        "message",
        "thinking",
        "tool_running",
        "tool_call",
        "tool_result",
        "status",
        "error",
        "done",
    ] = "message"
    agent: str
    content: str = ""
    timestamp: str = Field(default_factory=SourceMetadata.now_iso)
    report_ready: bool = False
