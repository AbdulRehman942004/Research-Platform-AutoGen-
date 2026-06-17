# Multi-Agent Research Platform (AG2 / AutoGen)

Submit a research question and watch a team of [AG2 (AutoGen)](https://github.com/ag2ai/ag2)
agents research it live, then download a fully-sourced PDF report. Every fact in
the report is traceable to a source (title, authors, URL, publish/access dates).

## How it works

A `GroupChat` orchestrated by a `GroupChatManager` runs five agents in an
enforced order (custom `speaker_selection_method`):

```
Admin (UserProxy) ──▶ Researcher ──▶ Organizer ──▶ Critic ──┐
   injects question     web_search    structures   reviews   │
   + executes tools     fetch_url     + [n] cites  citations  │
                        search_papers                         │
        ▲                                                     │
        └──────────────  loop back if not approved  ◀─────────┘
                                                      │ APPROVED
                                                      ▼
                                            Report Generator ──▶ PDF
                                              generate_pdf
```

- The **Researcher** must call a tool before asserting any fact; every tool call
  appends a `SourceMetadata` record to a per-session store and returns a `[n]`
  citation id.
- The **Critic** loops the draft back for revision until satisfied, then emits
  the literal token `APPROVED`.
- The **Report Generator** is unreachable until `APPROVED`; it builds the PDF
  body + References section directly from the metadata store.
- Each agent turn is streamed to the browser over a websocket.

## Layout

```
backend/
  app/
    agents/    researcher, organizer, critic, report_generator, group_chat
    tools/     web_search, fetch_url, search_papers, generate_pdf, metadata_store, safety, rate_limit
    models/    schemas.py  (SourceMetadata, API + websocket models)
    api/       main.py (FastAPI + websocket), session_store.py
    config.py  logging_config.py
  tests/       unit tests + speaker-selection integration test
  pyproject.toml  requirements.txt  .env.example
frontend/      index.html, app.js, styles.css  (served by FastAPI)
```

## Setup

Requires Python 3.10+. An `OPENAI_API_KEY` is the only required secret; the app
uses **GPT-4o** by default and falls back to keyless DuckDuckGo (web) and arXiv
(papers) so it runs without any search-API key.

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"        # or: pip install -r requirements.txt

# Configure secrets. A .env at the repo root or backend/ is auto-loaded.
cp .env.example .env           # then fill in OPENAI_API_KEY
```

### Configuration (`.env`)

| Variable           | Default  | Purpose                                            |
|--------------------|----------|----------------------------------------------------|
| `OPENAI_API_KEY`   | —        | **Required.** OpenAI key for the agents.           |
| `LLM_MODEL`        | `gpt-4o` | Chat model.                                        |
| `TAVILY_API_KEY`   | —        | Optional; enables Tavily web search if set.        |
| `MAX_ROUNDS`       | `30`     | Max GroupChat rounds before force-termination.     |
| `HUMAN_INPUT_MODE` | `NEVER`  | Autonomy mode for the Admin agent.                 |
| `LOG_LEVEL`        | `INFO`   | Logging verbosity.                                 |

## Run

```bash
cd backend
source .venv/bin/activate
uvicorn app.api.main:app --reload --port 8000
```

Open <http://localhost:8000>, enter a question, watch the conversation stream,
and download the PDF when it appears.

### API

- `POST /research` — `{ "question": str }` → `{ session_id, status }`
- `WS /ws/{session_id}` — streams `{ type, agent, content, timestamp, report_ready }`
- `GET /report/{session_id}` — the PDF (409 until ready)
- `GET /status/{session_id}` — session status

## Tests & linting

```bash
cd backend
source .venv/bin/activate
pytest            # unit tests + speaker-selection integration test
ruff check app tests
black app tests
```

## Security notes

- Secrets come only from environment / `.env` (git-ignored); `.env.example`
  ships with empty placeholders.
- `fetch_url` validates every URL and blocks private/loopback/link-local
  addresses (SSRF protection). No LLM output is ever `eval`/`exec`'d.
- External calls use `tenacity` retries with backoff and basic rate limiting,
  and tools return structured error payloads instead of crashing the agent loop.
