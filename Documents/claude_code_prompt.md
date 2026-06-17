# Development Brief: Multi-Agent Research Platform (AG2 / AutoGen)

## 1. Project Summary

Build a web application where a user submits a research question, a team of
AG2 (AutoGen) agents researches it collaboratively in a visible conversation,
and the user receives a downloadable PDF report at the end. Every fact pulled
from the web or from papers must be traceable to a source via metadata
(title, author, URL, publish date, access date).

**Framework note:** Use the `ag2` package (`pip install ag2`, aliases
`pyautogen` / `autogen`) — this is the actively maintained continuation of
the classic AutoGen 0.2 conversational architecture (`GroupChat`,
`GroupChatManager`, `UserProxyAgent`, `AssistantAgent`). Do not use
Microsoft's newer "Agent Framework" — it's a different, incompatible rewrite.

## 2. Architecture

```
USER (Frontend UI)
   │ research question
   ▼
UserProxyAgent ("Admin")
   │ injects task into GroupChat, holds termination/approval authority
   ▼
┌─────────────────────────────────────────────────────────┐
│                 GroupChat (AG2 / AutoGen)                 │
│           orchestrated by a GroupChatManager               │
│                                                             │
│   ┌───────────────┐      ┌────────────┐      ┌─────────┐  │
│   │  Researcher    │ ───► │  Organizer │ ───► │ Critic  │  │
│   │ (Web Scrapper) │      │            │      │         │  │
│   └───────┬────────┘      └────────────┘      └────┬────┘  │
│           │  Tools:                ▲               │       │
│           │  - web_search()        │  "needs more   │       │
│           │  - fetch_url()         └── sources /     │       │
│           │  - search_papers()         revise" loop  │       │
│           ▼                                          │       │
│     Metadata Store                                   │       │
│           │                              "APPROVED"  │       │
│           └──────────────────────► Report Generator ◄┘       │
│                                       (PDF Maker)              │
└─────────────────────────────────────────────────────────┘
                  │                              │
   live message   │                              │  finished PDF
   stream         ▼                              ▼
                Frontend UI                Download button
              (conversation panel)
```

Speaker order is NOT a free-for-all. Use a custom `speaker_selection_method`
function (or `allowed_or_disallowed_speaker_transitions`) on the
`GroupChatManager` to enforce: Researcher → Organizer → Critic → (loop back
to Researcher/Organizer OR proceed to Report Generator if Critic approves).
Report Generator must be unreachable until Critic emits an approval signal
(e.g. the literal string `APPROVED`).

## 3. Tech Stack

- **Backend:** Python, FastAPI, `ag2` for the agent layer
- **Realtime:** WebSocket endpoint to stream each agent turn to the frontend as it happens
- **LLM provider:** configurable via `OAI_CONFIG_LIST` / env vars (don't hardcode a single provider)
- **Web/paper retrieval:** a search API (e.g. Tavily, Bing, or SerpAPI) for general web, plus arXiv/Semantic Scholar API for academic sources
- **PDF generation:** `reportlab` or `WeasyPrint` (WeasyPrint if you want HTML/CSS-templated reports)
- **Frontend:** React (or plain HTML/JS if you want to keep it minimal) with a WebSocket client for the live conversation feed
- **Storage:** simple in-memory or SQLite store per session is fine for v1 — no need for a heavy DB unless asked

## 4. Agent Specifications

**UserProxyAgent ("Admin")**
Receives the research question from the API layer, injects it as the
initial message into the `GroupChat`, and is configured with
`human_input_mode="NEVER"` for the autonomous flow (or `"TERMINATE"` if you
want an optional human approval gate before PDF generation — make this
configurable).

**Researcher ("Web Scrapper")**
`AssistantAgent` with three registered tools/functions: `web_search`,
`fetch_url`, `search_papers`. System prompt should instruct it to always
call a tool before asserting a fact, and to never present unsourced claims.
Every tool call must return both content and a metadata record (see below).

**Organizer**
`AssistantAgent` with no tools. Takes the Researcher's findings (plus
accumulated metadata) and produces a structured draft with inline citation
markers (e.g. `[1]`, `[2]`) that map to entries in the metadata store.

**Critic**
`AssistantAgent` with no tools. Reviews the Organizer's draft for: (a) every
factual claim has a citation, (b) sources look credible (flag low-quality
domains), (c) coverage is adequate for the question asked. If gaps exist, it
responds with specific instructions for what to research further or revise,
and the conversation routes back to Researcher or Organizer. Once
satisfied, it must end its message with the literal token `APPROVED`.

**Report Generator ("PDF Maker")**
`AssistantAgent` with one tool: `generate_pdf(content, metadata_list)`. Only
becomes the active speaker after Critic's `APPROVED`. Compiles the
Organizer's final draft plus a formatted References/Sources section (built
from the metadata store) into a PDF, saves it, and returns a download path.

## 5. Metadata Schema

Define this as a Pydantic model and reuse it everywhere a source is touched:

```python
class SourceMetadata(BaseModel):
    source_type: Literal["web", "paper", "other"]
    title: str
    authors: list[str] = []
    url: str
    publisher_or_domain: str | None = None
    published_date: str | None = None   # ISO 8601, None if unknown
    accessed_date: str                   # ISO 8601, set at fetch time
    citation_id: int                     # sequential, used for [1], [2]... markers
```

Every call to `web_search`, `fetch_url`, or `search_papers` must append one
`SourceMetadata` entry to a shared store (e.g. a list on the `GroupChat`
context or a simple session-scoped object) before returning content to the
agent. The Report Generator reads this store directly — it should never
have to re-derive metadata from conversation text.

## 6. Tools

```python
def web_search(query: str) -> dict:
    """Search the web and return results + metadata for each hit."""

def fetch_url(url: str) -> dict:
    """Fetch and extract readable text from a specific URL, with metadata."""

def search_papers(query: str) -> dict:
    """Query arXiv/Semantic Scholar for academic sources, with metadata."""

def generate_pdf(content: str, metadata: list[SourceMetadata]) -> str:
    """Render the final report + references into a PDF, return file path."""
```

## 7. Backend API

- `POST /research` — body: `{ "question": str }`. Starts a session, kicks off the `GroupChat` in a background task, returns a `session_id`.
- `WS /ws/{session_id}` — streams each new agent message as JSON (`{agent, content, timestamp}`) as soon as it's produced. Use AG2's message hooks (e.g. a custom `print`-replacing callback or `register_reply`) to push into the websocket instead of buffering until the end.
- `GET /report/{session_id}` — returns the generated PDF once `Report Generator` has finished; 404/"not ready" before that.

## 8. Frontend Requirements

- Text input for the research question, with a submit action that calls `POST /research`
- A live conversation panel that connects to the websocket and appends each agent's message as it arrives, labeled by agent name (this is the "transparency" requirement — the user should watch the research happen, not just see a final answer)
- A download button that appears only once the PDF is ready, linking to `GET /report/{session_id}`

## 9. Coding Best Practices (please follow these closely)

- **Structure:** separate `agents/`, `tools/`, `api/`, `models/` (Pydantic schemas), and `frontend/` — don't put everything in one script.
- **Secrets:** all API keys (LLM provider, search API, etc.) come from environment variables loaded via `.env` (use `python-dotenv` or pydantic-settings). Commit a `.env.example` with empty placeholders; never commit a real `.env`.
- **Typing:** type-hint all function signatures; use Pydantic models for every structured payload (tool returns, API requests/responses, websocket messages) rather than passing around raw dicts.
- **Error handling:** wrap all external calls (search API, paper API, LLM calls) in try/except with retry-with-backoff (e.g. `tenacity`) rather than letting one flaky request kill the whole session. Tool functions should return a clear error payload rather than raising into the agent loop when a source is unreachable.
- **Logging:** use Python's `logging` module with a configured logger per module — no bare `print()` statements, especially in the agent tool layer where you'll want to debug what got fetched and when.
- **Rate limiting:** add basic throttling/backoff around the search and paper APIs so a single research session can't hammer a rate-limited provider.
- **Testing:** unit tests for the tools (mock the external HTTP calls), and at least one integration test that runs the agent pipeline against a mocked LLM/search layer to confirm the speaker-selection loop and metadata accumulation work end to end.
- **Linting/formatting:** `ruff` + `black` (or `ruff format`), and ideally a pre-commit config so this is enforced automatically.
- **Dependency pinning:** use `pyproject.toml` (or `requirements.txt`) with pinned versions, not loose `>=` everywhere, so the build is reproducible.
- **Security:** never `eval`/`exec` anything derived from LLM output; validate and sanitize URLs before fetching (block local/internal addresses to avoid SSRF); validate the user's research question input before passing it into the agent loop.
- **Docstrings:** every agent's system prompt and every tool function should have a clear docstring/comment explaining its role — this matters more than usual here since the "code" partly consists of prompts that define behavior.

## 10. Suggested Folder Structure

```
research-platform/
├── backend/
│   ├── agents/
│   │   ├── researcher.py
│   │   ├── organizer.py
│   │   ├── critic.py
│   │   ├── report_generator.py
│   │   └── group_chat.py        # GroupChat + speaker selection logic
│   ├── tools/
│   │   ├── web_search.py
│   │   ├── fetch_url.py
│   │   ├── search_papers.py
│   │   └── generate_pdf.py
│   ├── models/
│   │   └── schemas.py           # SourceMetadata, API request/response models
│   ├── api/
│   │   ├── main.py              # FastAPI app, routes, websocket
│   │   └── session_store.py
│   ├── tests/
│   ├── .env.example
│   └── pyproject.toml
└── frontend/
    └── ...
```

## 11. Suggested Build Order

1. Tools layer first — `web_search`, `fetch_url`, `search_papers` with metadata schema, fully unit-tested in isolation (no agents yet).
2. Single agent + tools sanity check — get the Researcher agent calling tools correctly and returning sourced content.
3. Full `GroupChat` with all four agents and the custom speaker-selection loop (Researcher → Organizer → Critic → loop or approve).
4. PDF generation from a hardcoded sample draft + metadata list, to validate the report layout independent of the agent loop.
5. Wire it all together behind FastAPI, add the websocket streaming.
6. Frontend: question input → live conversation panel → download button.
7. Add retries, logging, and tests throughout (don't leave this for the very end).

## 12. Definition of Done

- Submitting a question produces a visible, real-time multi-agent conversation in the UI.
- Every factual claim in the final report can be traced to an entry with full metadata.
- The Critic's revision loop demonstrably triggers at least once in a typical run (i.e. it's not just decorative).
- A PDF is downloadable at the end, containing the report body and a formatted references section.
- Core tools have unit tests; no hardcoded secrets anywhere in the repo.
