"""FastAPI application: REST routes, websocket streaming and static frontend.

Endpoints
---------
- ``POST /research``        -> start a session, returns ``session_id``.
- ``WS   /ws/{session_id}`` -> stream each agent turn as JSON.
- ``GET  /report/{session_id}`` -> download the generated PDF (404 until ready).
- ``GET  /status/{session_id}`` -> poll session status.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.session_store import session_manager
from app.config import get_settings
from app.logging_config import get_logger
from app.models.schemas import (
    AgentMessage,
    ResearchRequest,
    ResearchResponse,
    StatusResponse,
)

logger = get_logger(__name__)

app = FastAPI(title="Multi-Agent Research Platform", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

FRONTEND_DIR = Path(__file__).resolve().parent.parent.parent.parent / "frontend"


@app.on_event("startup")
async def _startup() -> None:
    settings = get_settings()
    if not settings.openai_api_key:
        logger.warning("OPENAI_API_KEY is not set — agent runs will fail until it is configured.")
    logger.info("Using LLM model: %s", settings.llm_model)


@app.post("/research", response_model=ResearchResponse)
async def start_research(req: ResearchRequest) -> ResearchResponse:
    """Validate the question, create a session and launch the agent pipeline."""
    question = req.question.strip()
    if not question:
        raise HTTPException(status_code=422, detail="Question must not be empty.")
    session = session_manager.create(question)
    session_manager.start(session)
    logger.info("Started research session %s", session.session_id)
    return ResearchResponse(session_id=session.session_id, status=session.status.value)


@app.get("/status/{session_id}", response_model=StatusResponse)
async def status(session_id: str) -> StatusResponse:
    """Return the current status of a session."""
    session = session_manager.get(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Unknown session.")
    return StatusResponse(
        session_id=session_id,
        status=session.status.value,
        report_ready=session.report_ready,
        error=session.error,
    )


@app.get("/report/{session_id}")
async def get_report(session_id: str) -> FileResponse:
    """Return the generated PDF, or 404/409 if it is not ready yet."""
    session = session_manager.get(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Unknown session.")
    if not session.report_ready:
        raise HTTPException(status_code=409, detail="Report not ready yet.")
    return FileResponse(
        path=str(session.pdf_path),
        media_type="application/pdf",
        filename=f"research_report_{session_id}.pdf",
    )


@app.websocket("/ws/{session_id}")
async def websocket_endpoint(websocket: WebSocket, session_id: str) -> None:
    """Stream each agent message to the client as it is produced."""
    await websocket.accept()
    session = session_manager.get(session_id)
    if session is None:
        await websocket.send_json(
            AgentMessage(type="error", agent="system", content="Unknown session.").model_dump()
        )
        await websocket.close()
        return

    # Replay any messages already produced before the client connected.
    for msg in list(session.history):
        await websocket.send_json(msg.model_dump())

    queue = session.queue
    try:
        while True:
            if queue is None:
                await asyncio.sleep(0.1)
                queue = session.queue
                continue
            message: AgentMessage = await queue.get()
            await websocket.send_json(message.model_dump())
            if message.type in ("done", "error"):
                break
    except WebSocketDisconnect:
        logger.info("Client disconnected from session %s", session_id)
    finally:
        try:
            await websocket.close()
        except RuntimeError:
            pass


@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}


# Serve the static frontend at the root. Mounted last so API routes win.
if FRONTEND_DIR.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
