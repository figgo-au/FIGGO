"""SHARED entry point -- wires Track A to Track B and holds no logic of its own (EPIC.md §4.1).

Every endpoint here is a two-line adapter: parse the request, call into the module that
owns the behaviour, hand back the shape in `contracts.py`. If logic starts accumulating in
this file, it belongs in `agent/` or `voice/` instead.

Run it with:  uvicorn demo:app --reload
"""

from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, PlainTextResponse
from pydantic import BaseModel

from agent import conversation, report

load_dotenv()

app = FastAPI(title="CareTide CRM -- AI receptionist demo")

VOICE_INDEX = Path(__file__).parent / "voice" / "static" / "index.html"


class MessageIn(BaseModel):
    call_id: str
    text: str


class CallIn(BaseModel):
    call_id: str


# --- Track B: the agent (KALAM) ----------------------------------------------


@app.post("/api/call/start")
def call_start() -> dict:
    call_id, greeting = conversation.start_call()
    return {"call_id": call_id, "greeting": greeting}


@app.post("/api/call/message")
def call_message(body: MessageIn) -> dict:
    try:
        reply, turns = conversation.handle_message(body.call_id, body.text)
    except conversation.UnknownCallError:
        raise HTTPException(status_code=404, detail="unknown call_id")
    return {"reply": reply, "turns": turns}


@app.post("/api/call/end")
def call_end(body: CallIn) -> dict:
    try:
        turns = conversation.end_call(body.call_id)
    except conversation.UnknownCallError:
        raise HTTPException(status_code=404, detail="unknown call_id")

    return {"report": report.generate_report(turns)}


# --- Track A: the browser UI (NIKHIL) ----------------------------------------


@app.get("/")
def index():
    """Serves `voice/static/index.html` once Nikhil's A1 lands."""
    if VOICE_INDEX.exists():
        return FileResponse(VOICE_INDEX)
    return PlainTextResponse(
        "voice/static/index.html doesn't exist yet (Nikhil, A1). "
        "The three /api/call/* endpoints are live -- try /docs.",
        status_code=503,
    )
