# Multi-Agent Research Platform (AG2 / AutoGen)

Submit a research question and watch a team of [AG2 (AutoGen)](https://github.com/ag2ai/ag2)
agents research it live, then download a fully-sourced PDF report. Every fact in
the report is traceable to a source (title, authors, URL, publish/access dates).

- **Backend** — FastAPI + AG2, runs on **:8000**.
- **Frontend** — Next.js (App Router, TypeScript, Tailwind), runs on **:3000**.

## How it works

A `GroupChat` orchestrated by a `GroupChatManager` runs five agents in an
enforced order (custom `speaker_selection_method`):

```
            (HITL) Clarifier ── ambiguous? ── ask user 1-2 questions ── wait
                  │ clear / answered
                  ▼
Admin (UserProxy) ──▶ Researcher ──▶ Organizer ──▶ Critic ──┐
   injects question     web_search    structures   scores    │
   + executes tools     fetch_url     + [n] cites  CONFIDENCE │
                        search_papers              (Claude)   │
        ▲                                                     │
        └────────  confidence < threshold → loop back  ◀──────┘
                                                      │ confidence ≥ threshold
                                                      │ OR loop cap reached
                                                      ▼
                                            Report Generator ──▶ PDF
                                              generate_pdf
```

- **Clarifier (HITL)** — before research, an OpenAI triage step decides whether
  the question is too vague. If so, it asks the user 1-2 clarifying questions and
  the run **pauses** until the user answers (resumable, cancellable).
- **Researcher** — must call a tool before asserting any fact; every tool call
  appends a `SourceMetadata` record to a per-session store and returns a `[n]`
  citation id.
- **Critic (Anthropic / Claude)** — reviews the draft and ends each message with
  `CONFIDENCE: <0-100>`. Research loops back until the score meets the threshold
  (default **80**) or the loop cap is reached (default **5**) — there is no binary
  approval token.
- **Report Generator** — unreachable until the confidence gate clears; builds the
  PDF body + References section directly from the metadata store.
- Every agent turn — plus live "thinking", "running tool" and confidence
  indicators — is streamed to the browser over a websocket. The user can **cancel
  mid-run** at any point.

## Layout

```
backend/
  app/
    agents/    researcher, organizer, critic (Claude), report_generator,
               clarifier (HITL), group_chat (confidence loop + cancel)
    tools/     web_search, fetch_url, search_papers, generate_pdf, metadata_store, safety
    models/    schemas.py  (SourceMetadata, API + websocket models)
    api/       main.py (FastAPI, websocket, reply/cancel), session_store.py
    config.py  logging_config.py
  tests/       unit tests + speaker-selection / confidence integration tests
  pyproject.toml  requirements.txt  .env.example
frontend/      Next.js app (app/, components/, lib/) — separate dev server
```

## Setup

### 1. Backend (Python 3.10+)

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"        # or: pip install -r requirements.txt

# A .env at the repo root or backend/ is auto-loaded.
cp .env.example .env           # then fill in the keys below
```

| Variable               | Default              | Purpose                                              |
|------------------------|----------------------|------------------------------------------------------|
| `OPENAI_API_KEY`       | —                    | **Required.** Researcher/Organizer/Report/Clarifier. |
| `LLM_MODEL`            | `gpt-4o`             | OpenAI chat model.                                   |
| `ANTHROPIC_API_KEY`    | —                    | **Required.** Used by the Critic.                    |
| `CRITIC_MODEL`         | `claude-sonnet-4-6`  | Claude model for the Critic.                         |
| `TAVILY_API_KEY`       | —                    | Optional; enables Tavily web search if set.          |
| `CONFIDENCE_THRESHOLD` | `80`                 | Critic confidence needed to publish.                 |
| `MAX_CRITIC_LOOPS`     | `5`                  | Max revision cycles before forcing completion.       |
| `LOG_LEVEL`            | `INFO`               | Logging verbosity.                                   |

### 2. Frontend

```bash
cd frontend
npm install
# API base defaults to http://localhost:8000 (override in .env.local)
```

## Run (two terminals)

```bash
# Terminal 1 — backend
cd backend && source .venv/bin/activate
uvicorn app.api.main:app --reload --port 8000

# Terminal 2 — frontend
cd frontend && npm run dev      # http://localhost:3000
```

Open <http://localhost:3000>, ask a question, watch the agents work, answer any
clarifying question, and download the PDF when it appears.

### API

- `POST /research` — `{ "question": str }` → `{ session_id, status }`
- `WS /ws/{session_id}` — streams events: `message`, `thinking`, `tool_running`,
  `tool_call`, `tool_result`, `confidence`, `clarify`, `status`, `done`,
  `cancelled`, `error`.
- `POST /sessions/{session_id}/reply` — `{ "text": str }` (answer a clarification).
- `POST /sessions/{session_id}/cancel` — stop the run.
- `GET /report/{session_id}` — the PDF (409 until ready).
- `GET /status/{session_id}` — session status.

## Tests & linting

```bash
cd backend && source .venv/bin/activate
pytest                 # tool units + speaker-selection / confidence integration tests
ruff check app tests
black app tests

cd ../frontend && npm run build   # type-check + production build
```

## Security notes

- Secrets come only from environment / `.env` (git-ignored); `.env.example`
  ships with empty placeholders.
- `fetch_url` validates every URL and blocks private/loopback/link-local
  addresses (SSRF protection); it uses a browser User-Agent and retries only
  transient errors. No LLM output is ever `eval`/`exec`'d.
- External calls use `tenacity` retries with backoff, and tools return structured
  error payloads instead of crashing the agent loop.
