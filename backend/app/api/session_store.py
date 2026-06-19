"""Session lifecycle: run the agent pipeline and stream turns to the websocket.

Each research session owns a :class:`MetadataStore`, a status, and an
``asyncio.Queue`` of :class:`AgentMessage` events. The AG2 group chat is
blocking, so it runs in a worker thread; its ``on_message`` callback hands
events back to the event loop thread-safely.
"""

from __future__ import annotations

import asyncio
import threading
import uuid
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

from app.agents.clarifier import assess_question
from app.agents.group_chat import SessionCancelled, build_group_chat
from app.config import get_settings
from app.logging_config import get_logger
from app.models.schemas import AgentMessage, CitationRef
from app.tools.metadata_store import MetadataStore

logger = get_logger(__name__)

# Maximum time to wait for the user's clarification answer before giving up.
_CLARIFY_TIMEOUT_SECONDS = 600


class SessionStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    AWAITING_INPUT = "awaiting_input"
    DONE = "done"
    ERROR = "error"
    CANCELLED = "cancelled"


def _parse_payload(content: str):
    """Best-effort parse of a serialised dict (JSON or Python repr)."""
    import ast
    import json

    for parser in (json.loads, ast.literal_eval):
        try:
            return parser(content)
        except (ValueError, SyntaxError):
            continue
    return None


def _arg_preview(arguments: str) -> str:
    """Extract a short, human-friendly preview of a tool call's arguments."""
    data = _parse_payload(arguments) if arguments else None
    if not isinstance(data, dict):
        return ""
    for key in ("query", "url", "title"):
        if data.get(key):
            value = str(data[key])
            return value if len(value) <= 90 else value[:87] + "…"
    # Fall back to the first scalar value.
    for value in data.values():
        if isinstance(value, str | int | float):
            value = str(value)
            return value if len(value) <= 90 else value[:87] + "…"
    return ""


def _summarise_tool_result(content: str) -> str:
    """Turn a serialised ToolResult into a short, readable summary."""
    payload = _parse_payload(content)
    if isinstance(payload, dict):
        if payload.get("ok") is False:
            return f"⚠️ {payload.get('error', 'tool error')}"
        sources = payload.get("sources") or []
        if sources:
            titles = "\n".join(
                f"{s.get('citation_id')}. {s.get('title', 'Untitled')}" for s in sources[:8]
            )
            more = "" if len(sources) <= 8 else f"\n…and {len(sources) - 8} more"
            label = "source" if len(sources) == 1 else "sources"
            return f"Found {len(sources)} {label}:\n{titles}{more}"
        body = (payload.get("content") or "").strip()
        return body[:280] + ("…" if len(body) > 280 else "")
    # A bare string (e.g. the generate_pdf file path).
    if content and ".pdf" in content:
        return "✅ PDF report generated."
    return (content or "").strip()[:280]


def classify_message(raw: dict) -> tuple[str, str] | None:
    """Classify a raw GroupChat message into a (type, content) pair for the UI.

    Returns ``None`` for messages that should not be shown (empty filler).
    """
    content = raw.get("content")
    if isinstance(content, str) and content.strip().lower() == "none":
        content = ""
    content = content or ""

    tool_calls = raw.get("tool_calls")
    if tool_calls:
        parts = []
        for tc in tool_calls:
            if tc.get("type") != "function":
                continue
            fn = tc.get("function", {})
            name = fn.get("name", "tool")
            preview = _arg_preview(fn.get("arguments") or "")
            parts.append(f"{name}({preview})" if preview else name)
        return ("tool_call", ", ".join(parts) or "tool")

    if raw.get("role") in ("tool", "function") or "tool_responses" in raw:
        # When several tools are called at once, AG2 bundles their replies into
        # a `tool_responses` list; summarise each one and join them.
        responses = raw.get("tool_responses")
        if isinstance(responses, list) and responses:
            summaries = [_summarise_tool_result(r.get("content") or "") for r in responses]
            return ("tool_result", "\n".join(s for s in summaries if s))
        return ("tool_result", _summarise_tool_result(content))

    text = content.strip()
    if not text:
        return None
    return ("message", text)


@dataclass
class Session:
    """In-memory state for one research run."""

    session_id: str
    question: str
    status: SessionStatus = SessionStatus.PENDING
    error: str | None = None
    pdf_path: Path | None = None
    store: MetadataStore = field(default_factory=MetadataStore)
    # Filled in once the run starts (needs the running event loop).
    queue: asyncio.Queue[AgentMessage] | None = None
    loop: asyncio.AbstractEventLoop | None = None
    history: list[AgentMessage] = field(default_factory=list)
    # HITL + cancellation control (set from the API thread, read in the worker).
    cancel_event: threading.Event = field(default_factory=threading.Event)
    reply_event: threading.Event = field(default_factory=threading.Event)
    reply_text: str | None = None

    @property
    def report_ready(self) -> bool:
        return self.pdf_path is not None and self.pdf_path.exists()


class SessionManager:
    """Creates sessions and launches their agent pipelines."""

    def __init__(self) -> None:
        self._sessions: dict[str, Session] = {}
        self._lock = threading.Lock()

    def create(self, question: str) -> Session:
        session = Session(session_id=uuid.uuid4().hex, question=question)
        with self._lock:
            self._sessions[session.session_id] = session
        return session

    def get(self, session_id: str) -> Session | None:
        with self._lock:
            return self._sessions.get(session_id)

    def submit_reply(self, session: Session, text: str) -> None:
        """Provide the user's answer to a pending clarification and resume."""
        session.reply_text = text
        session.reply_event.set()

    def cancel(self, session: Session) -> None:
        """Request cancellation of a running session at the next safe point."""
        session.cancel_event.set()
        # Unblock the pipeline if it is waiting for a clarification answer.
        session.reply_event.set()

    # ------------------------------------------------------------------ #
    # Running the pipeline
    # ------------------------------------------------------------------ #

    def start(self, session: Session) -> None:
        """Kick off the agent pipeline in a background thread for ``session``."""
        session.loop = asyncio.get_running_loop()
        session.queue = asyncio.Queue()
        session.status = SessionStatus.RUNNING
        thread = threading.Thread(
            target=self._run_pipeline,
            args=(session,),
            name=f"chat-{session.session_id}",
            daemon=True,
        )
        thread.start()

    # Transient indicators are streamed live but not replayed on reconnect.
    _TRANSIENT = {"thinking", "tool_running"}

    def _emit(self, session: Session, message: AgentMessage) -> None:
        """Thread-safely push a streamed message onto the session's async queue."""
        if message.type not in self._TRANSIENT:
            # Keep only the latest citation snapshot in replay history.
            if message.type == "sources":
                session.history = [m for m in session.history if m.type != "sources"]
            session.history.append(message)
        if session.loop is not None and session.queue is not None:
            session.loop.call_soon_threadsafe(session.queue.put_nowait, message)

    def _emit_sources(self, session: Session) -> None:
        """Emit the full citation map (id -> title/url) for the session so far."""
        refs = [
            CitationRef(
                citation_id=s.citation_id,
                title=s.title,
                url=s.url,
                source_type=s.source_type,
            )
            for s in session.store.all()
        ]
        if refs:
            self._emit(session, AgentMessage(type="sources", agent="system", sources=refs))

    def _run_pipeline(self, session: Session) -> None:
        """Blocking entry point executed in the worker thread."""

        def on_message(speaker: str, raw: dict) -> None:
            # The group chat manager's bookkeeping messages are not shown.
            if speaker.lower() in ("manager", "chat_manager"):
                return
            classified = classify_message(raw)
            if classified is None:
                return
            msg_type, content = classified
            self._emit(session, AgentMessage(type=msg_type, agent=speaker, content=content))
            # After a tool returns, push the current citation map so the UI can
            # turn inline [n] markers into clickable links to the source.
            if msg_type == "tool_result":
                self._emit_sources(session)

        def on_event(event_type: str, agent: str, content: str) -> None:
            # thinking / tool_running / confidence indicators from speaker selection.
            self._emit(session, AgentMessage(type=event_type, agent=agent, content=content))

        try:
            # --- HITL: clarify an ambiguous question before researching. ---
            question = self._maybe_clarify(session)
            if question is None:
                return  # cancelled during clarification

            admin, manager = build_group_chat(
                session.session_id,
                session.store,
                on_message,
                on_event,
                cancel_event=session.cancel_event,
            )
            session.status = SessionStatus.RUNNING
            self._emit(
                session,
                AgentMessage(type="status", agent="system", content="Research session started."),
            )
            admin.initiate_chat(manager, message=question, clear_history=True)

            pdf_path = get_settings().reports_path / f"{session.session_id}.pdf"
            if pdf_path.exists():
                session.pdf_path = pdf_path
                session.status = SessionStatus.DONE
                final = AgentMessage(
                    type="done", agent="system", content="Report ready.", report_ready=True
                )
            else:
                session.status = SessionStatus.DONE
                final = AgentMessage(
                    type="done",
                    agent="system",
                    content="Session finished, but no PDF was produced.",
                    report_ready=False,
                )
            self._emit(session, final)
        except SessionCancelled:
            logger.info("Session %s cancelled by user", session.session_id)
            session.status = SessionStatus.CANCELLED
            self._emit(
                session,
                AgentMessage(
                    type="cancelled", agent="system", content="Research cancelled by user."
                ),
            )
        except Exception as exc:  # noqa: BLE001 - capture and surface to the client
            logger.exception("Pipeline failed for session %s", session.session_id)
            session.status = SessionStatus.ERROR
            session.error = str(exc)
            self._emit(
                session,
                AgentMessage(type="error", agent="system", content=f"Session failed: {exc}"),
            )

    def _maybe_clarify(self, session: Session) -> str | None:
        """Run the clarifier; pause for the user's answer if the question is vague.

        Returns the (possibly refined) question to research, or ``None`` if the
        session was cancelled while waiting for the user.
        """
        if session.cancel_event.is_set():
            raise SessionCancelled

        self._emit(
            session,
            AgentMessage(type="status", agent="system", content="Reviewing your question…"),
        )
        decision = assess_question(session.question)
        if not decision["needs_clarification"] or not decision["questions"]:
            return session.question

        questions = decision["questions"]
        session.status = SessionStatus.AWAITING_INPUT
        self._emit(
            session,
            AgentMessage(
                type="clarify",
                agent="Clarifier",
                content="Before I start, could you clarify a couple of things?",
                questions=questions,
            ),
        )

        # Wait for the user's reply, staying responsive to cancellation.
        waited = 0.0
        while not session.reply_event.wait(timeout=0.5):
            if session.cancel_event.is_set():
                raise SessionCancelled
            waited += 0.5
            if waited >= _CLARIFY_TIMEOUT_SECONDS:
                self._emit(
                    session,
                    AgentMessage(
                        type="status",
                        agent="system",
                        content=(
                            "No clarification received — proceeding with the " "original question."
                        ),
                    ),
                )
                return session.question

        if session.cancel_event.is_set():
            raise SessionCancelled

        reply = (session.reply_text or "").strip()
        refined = session.question
        if reply:
            refined = (
                f"{session.question}\n\n"
                f"Additional context from the user (answering: "
                f"{' | '.join(questions)}):\n{reply}"
            )
        return refined


# Module-level singleton used by the API routes.
session_manager = SessionManager()
