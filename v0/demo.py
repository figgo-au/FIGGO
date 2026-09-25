"""SHARED entry point -- wires Track A to Track B and holds no logic of its own (EPIC.md §4.1).

Every endpoint here is a two-line adapter: parse the request, call into the module that
owns the behaviour, hand back the shape in `contracts.py`. If logic starts accumulating in
this file, it belongs in `agent/`, `crm/` or `voice/` instead.

Run it with:  uvicorn demo:app --reload
"""

from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, PlainTextResponse
from pydantic import BaseModel

from agent import conversation, report
from crm import listings, store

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
    """End the call, summarise it, and file it against the listings it was about.

    The filing is what turns a one-off conversation into CRM history: the caller becomes a
    contact (if they gave a name or number), and the call lands on the timeline of every
    listing the model says came up.
    """
    try:
        # Read the shortlist first -- end_call drops the call's state.
        shown = conversation.call_shortlist(body.call_id)
        turns = conversation.end_call(body.call_id)
    except conversation.UnknownCallError:
        raise HTTPException(status_code=404, detail="unknown call_id")

    call_report = report.generate_report(turns, shown_listing_ids=shown["discussed"])

    contact = store.upsert_contact(
        name=call_report["caller_name"],
        phone=call_report["caller_contact"],
    )
    record = store.record_call(
        call_id=body.call_id,
        contact_id=contact["id"] if contact else None,
        listing_ids=call_report["listings_discussed"],
        classification=call_report["classification"],
        summary=call_report["reason_for_call"],
        report=call_report,
        direction="incoming",
    )

    return {"report": call_report, "call_record": store.hydrate(record)}


# --- CRM: listings, contacts, call history -----------------------------------


@app.get("/api/listings")
def get_listings() -> dict:
    """The listing book, each row carrying a count of the calls filed against it.

    Counts come from one grouped query rather than a query per listing. With 26 listings
    the per-listing version cost 26 database round trips and took over six seconds; this
    is a single round trip however long the book gets.
    """
    stats = store.call_stats_by_listing()
    empty = {"call_count": 0, "hot_count": 0}
    return {
        "listings": [
            {**listing, **stats.get(listing["id"], empty)}
            for listing in listings.all_listings()
        ]
    }


@app.get("/api/listings/{listing_id}")
def get_listing(listing_id: str) -> dict:
    listing = listings.get(listing_id)
    if listing is None:
        raise HTTPException(status_code=404, detail="unknown listing")
    # One query with the caller joined in, rather than the calls plus one query per row.
    return {"listing": listing, "calls": store.hydrated_calls_for_listing(listing_id)}


@app.get("/api/contacts")
def get_contacts() -> dict:
    return {"contacts": store.all_contacts()}


@app.post("/api/reset")
def reset() -> dict:
    """Reseed the CRM between demo runs."""
    store.reset()
    return {"ok": True, "calls": len(store.all_calls())}


# --- Track A: the browser UI (NIKHIL) ----------------------------------------


@app.get("/")
def index():
    """Serves `voice/static/index.html`."""
    if VOICE_INDEX.exists():
        return FileResponse(VOICE_INDEX)
    return PlainTextResponse(
        "voice/static/index.html doesn't exist yet (Nikhil, A1). "
        "The three /api/call/* endpoints are live -- try /docs.",
        status_code=503,
    )
