"""GroupChat assembly and the custom speaker-selection loop.

Wires the five agents together, registers the session-bound tools, and enforces
the pipeline order:

    Admin → Researcher → (tool exec via Admin) → Researcher → Organizer →
    Critic → [confidence < threshold → loop back to Researcher]
           OR [confidence ≥ threshold or loop cap reached → ReportGenerator]
    → (generate_pdf via Admin) → ReportGenerator → TERMINATE

The Report Generator is unreachable until the Critic's confidence score meets
the threshold (or the revision-loop cap is hit). A custom
``speaker_selection_method`` (a plain function) encodes all transitions,
including routing tool calls to the executor and supporting mid-run cancellation.
"""

from __future__ import annotations

import threading
from collections.abc import Callable

from autogen import (
    Agent,
    AssistantAgent,
    GroupChat,
    GroupChatManager,
    UserProxyAgent,
    register_function,
)

from app.agents.context import build_context_transforms
from app.agents.critic import CRITIC_NAME, build_critic, parse_confidence
from app.agents.organizer import ORGANIZER_NAME, build_organizer
from app.agents.report_generator import REPORT_GENERATOR_NAME, build_report_generator
from app.agents.researcher import RESEARCHER_NAME, build_researcher
from app.config import get_settings
from app.logging_config import get_logger
from app.tools.fetch_url import make_fetch_url
from app.tools.generate_pdf import make_generate_pdf
from app.tools.metadata_store import MetadataStore
from app.tools.search_papers import make_search_papers
from app.tools.web_search import make_web_search

logger = get_logger(__name__)

ADMIN_NAME = "Admin"


class SessionCancelled(Exception):
    """Raised inside the group chat when the user cancels the run."""


class StreamingGroupChat(GroupChat):
    """GroupChat that emits every appended message through a callback.

    ``append`` is the single funnel all messages pass through, so overriding it
    lets us stream each agent turn (including tool results) to the websocket and
    honour a mid-run cancellation request at the next message boundary.
    """

    def __init__(
        self,
        *args,
        on_message: Callable[[str, dict], None] | None = None,
        cancel_event: threading.Event | None = None,
        **kwargs,
    ):
        super().__init__(*args, **kwargs)
        self._on_message = on_message
        self._cancel_event = cancel_event

    def append(self, message: dict, speaker: Agent) -> None:
        if self._cancel_event is not None and self._cancel_event.is_set():
            raise SessionCancelled
        super().append(message, speaker)
        if self._on_message is not None:
            try:
                self._on_message(speaker.name, self.messages[-1])
            except Exception:  # noqa: BLE001 - streaming must never break the chat
                logger.exception("on_message callback failed")


def _last_tool_call_names(messages: list[dict]) -> list[str]:
    """Return the function names from the most recent tool-call message, if any."""
    for msg in reversed(messages):
        if msg.get("tool_calls"):
            return [
                tc["function"]["name"] for tc in msg["tool_calls"] if tc.get("type") == "function"
            ]
        if msg.get("function_call"):
            return [msg["function_call"]["name"]]
    return []


def _is_tool_call(msg: dict) -> bool:
    return bool(msg.get("tool_calls") or msg.get("function_call"))


def _is_tool_result(msg: dict) -> bool:
    return msg.get("role") in ("tool", "function") or "tool_responses" in msg


def build_speaker_selection(
    agents: dict[str, Agent],
    on_event: Callable[[str, str, str], None] | None = None,
    cancel_event: threading.Event | None = None,
) -> Callable[[Agent, GroupChat], Agent]:
    """Build the speaker-selection function enforcing the research pipeline.

    ``agents`` maps role names to agent instances. ``on_event(type, agent,
    content)`` (optional) surfaces live UI indicators (``thinking``,
    ``tool_running``, and ``confidence`` after each Critic review). The Critic's
    confidence score gates progression: research loops back until the score
    meets the configured threshold or the loop cap is reached.
    """
    admin = agents[ADMIN_NAME]
    researcher = agents[RESEARCHER_NAME]
    organizer = agents[ORGANIZER_NAME]
    critic = agents[CRITIC_NAME]
    report_generator = agents[REPORT_GENERATOR_NAME]

    settings = get_settings()
    threshold = settings.confidence_threshold
    max_loops = settings.max_critic_loops
    # Mutable counter shared across calls (closure state).
    state = {"critic_loops": 0}

    def decide(last_speaker: Agent, messages: list[dict]) -> Agent:
        if not messages:
            return researcher
        last = messages[-1]

        # 1) A tool call must be executed by the Admin (the only executor).
        if _is_tool_call(last):
            return admin

        # 2) After the Admin executes a tool, route back to whoever called it.
        if last_speaker is admin and _is_tool_result(last):
            if "generate_pdf" in _last_tool_call_names(messages):
                return report_generator
            return researcher

        # 3) Admin's first turn is the injected question -> start researching.
        if last_speaker is admin:
            return researcher

        # 4) Researcher finished gathering -> Organizer drafts.
        if last_speaker is researcher:
            return organizer

        # 5) Organizer produced a draft -> Critic reviews.
        if last_speaker is organizer:
            return critic

        # 6) Critic: confidence gate decides proceed vs. revise.
        if last_speaker is critic:
            content = last.get("content") or ""
            confidence = parse_confidence(content)
            state["critic_loops"] += 1
            loops = state["critic_loops"]
            score = confidence if confidence is not None else 0
            if on_event is not None:
                on_event("confidence", CRITIC_NAME, f"{score}|{threshold}|{loops}|{max_loops}")
            if confidence is not None and confidence >= threshold:
                logger.info("Critic confidence %d ≥ %d — proceeding to report.", score, threshold)
                return report_generator
            if loops >= max_loops:
                logger.info(
                    "Critic loop cap reached (%d/%d) at confidence %d — proceeding.",
                    loops,
                    max_loops,
                    score,
                )
                return report_generator
            logger.info(
                "Critic confidence %d < %d (loop %d/%d) — revising.",
                score,
                threshold,
                loops,
                max_loops,
            )
            return researcher

        # 7) Report Generator spoke without a tool call (post-PDF confirmation).
        if last_speaker is report_generator:
            return admin

        # Fallback: keep the loop alive by returning to the Researcher.
        return researcher

    def select_speaker(last_speaker: Agent, groupchat: GroupChat) -> Agent:
        if cancel_event is not None and cancel_event.is_set():
            raise SessionCancelled
        messages = groupchat.messages
        nxt = decide(last_speaker, messages)
        if on_event is not None:
            last = messages[-1] if messages else {}
            if nxt is admin and _is_tool_call(last):
                # A tool is about to run — show a "running tool" indicator.
                tools = ", ".join(_last_tool_call_names(messages)) or "tool"
                on_event("tool_running", last_speaker.name, tools)
            elif nxt is not admin:
                # An LLM agent is about to compose — show a "thinking" indicator.
                on_event("thinking", nxt.name, "")
        return nxt

    return select_speaker


def _is_termination_msg(msg: dict) -> bool:
    content = msg.get("content")
    return isinstance(content, str) and "TERMINATE" in content.upper()


def _attach_context_limit(agent: AssistantAgent) -> None:
    """Cap the accumulated history each agent sends to the model per turn.

    The GroupChat passes the full message history to every agent; on a low
    tokens-per-minute plan that can exceed the provider limit in a single
    request. The transform chain keeps the original task plus recent turns,
    clips oversized messages (e.g. long page fetches), and repairs tool-call
    pairing so the truncated history stays valid.
    """
    build_context_transforms().add_to_agent(agent)


def build_group_chat(
    session_id: str,
    store: MetadataStore,
    on_message: Callable[[str, dict], None] | None = None,
    on_event: Callable[[str, str, str], None] | None = None,
    cancel_event: threading.Event | None = None,
) -> tuple[UserProxyAgent, GroupChatManager]:
    """Assemble the agents, tools and manager for one research session.

    Returns the ``Admin`` user proxy (used to initiate the chat) and the
    configured ``GroupChatManager``.
    """
    settings = get_settings()
    llm_config = settings.llm_config()

    # The Admin both injects the task and acts as the tool executor. It runs
    # fully autonomously (NEVER) so the server never blocks on stdin.
    admin = UserProxyAgent(
        name=ADMIN_NAME,
        human_input_mode="NEVER",
        code_execution_config=False,
        default_auto_reply="",
        is_termination_msg=_is_termination_msg,
        description="Injects the research question and executes tool calls.",
        llm_config=False,
    )

    researcher = build_researcher(llm_config)
    organizer = build_organizer(llm_config)
    critic = build_critic(settings.critic_llm_config())  # Anthropic / Claude
    report_generator = build_report_generator(llm_config)

    # Keep each per-turn request within the provider's tokens-per-minute budget.
    for agent in (researcher, organizer, critic, report_generator):
        _attach_context_limit(agent)

    # Register retrieval tools: Researcher proposes, Admin executes.
    register_function(
        make_web_search(store),
        caller=researcher,
        executor=admin,
        name="web_search",
        description="Search the web for a query and return results with source metadata.",
    )
    register_function(
        make_fetch_url(store),
        caller=researcher,
        executor=admin,
        name="fetch_url",
        description="Fetch and extract readable text from a specific URL, with metadata.",
    )
    register_function(
        make_search_papers(store),
        caller=researcher,
        executor=admin,
        name="search_papers",
        description="Search arXiv for academic papers, with full source metadata.",
    )
    # Report tool: ReportGenerator proposes, Admin executes.
    register_function(
        make_generate_pdf(store, session_id),
        caller=report_generator,
        executor=admin,
        name="generate_pdf",
        description="Render the approved report + references into a PDF and return its path.",
    )

    agents = {
        ADMIN_NAME: admin,
        RESEARCHER_NAME: researcher,
        ORGANIZER_NAME: organizer,
        CRITIC_NAME: critic,
        REPORT_GENERATOR_NAME: report_generator,
    }

    group_chat = StreamingGroupChat(
        agents=list(agents.values()),
        messages=[],
        max_round=settings.max_rounds,
        speaker_selection_method=build_speaker_selection(agents, on_event, cancel_event),
        send_introductions=True,
        on_message=on_message,
        cancel_event=cancel_event,
    )

    manager = GroupChatManager(
        groupchat=group_chat,
        llm_config=llm_config,
        is_termination_msg=_is_termination_msg,
        name="manager",
    )
    return admin, manager
