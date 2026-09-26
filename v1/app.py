"""v1 web server: chat with the campaign agent, review the campaign, approve, publish.

    cd v1 && uvicorn app:app --reload

Flow: the customer types a brief -> the agent plans and saves a campaign -> every post waits
for approval with a proposed time -> the customer edits times and approves -> the scheduler
publishes each post when its time comes.
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

import config
import db
import scheduler
from business.profile import get_profile
from pg_store import ensure_business
from campaigns import agent
from publishing import get_publisher
from store import get_store

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
WEB = Path(__file__).parent / "web"
MIN_LEAD = timedelta(minutes=1)


@asynccontextmanager
async def lifespan(_app):
    # Postgres when DATABASE_URL is set; the JSON store needs none of this.
    if db.is_enabled():
        applied = db.apply_migrations()
        if applied:
            logging.getLogger(__name__).info("applied migrations: %s", ", ".join(applied))
        # campaigns and posts carry a foreign key to businesses, so the row for whoever
        # we are writing as has to exist first. Onboarding will do this for real ones.
        ensure_business(get_profile())
    worker = scheduler.Scheduler()
    worker.start()
    yield
    worker.stop()


app = FastAPI(title="CareTide v1 — campaigns", lifespan=lifespan)


class ChatIn(BaseModel):
    message: str
    session_id: str | None = None


class RescheduleIn(BaseModel):
    date: str   # YYYY-MM-DD, business-local
    time: str   # HH:MM, business-local


def _tz() -> ZoneInfo:
    return ZoneInfo(get_profile()["timezone"])


def _post_or_404(post_id: str) -> dict:
    post = get_store().get_post(post_id)
    if post is None:
        raise HTTPException(404, "unknown post")
    return post


# --- Pages & status --------------------------------------------------------------------

@app.get("/")
def index():
    return FileResponse(WEB / "index.html")


@app.get("/api/health")
def health() -> dict:
    publisher = get_publisher()
    profile = get_profile()
    return {
        "model": config.MODEL,
        "effort": config.EFFORT,
        "publisher": publisher.name,
        "live": publisher.live,
        "publisher_detail": publisher.describe(),
        "business": profile["name"],
        "business_is_demo": profile.get("is_demo", False),
        "timezone": profile["timezone"],
        "now_local": datetime.now(_tz()).strftime("%a %d %b %Y, %H:%M"),
    }


# --- Agent -----------------------------------------------------------------------------

@app.post("/api/chat")
def chat(body: ChatIn) -> dict:
    if not body.message.strip():
        raise HTTPException(400, "empty message")
    return agent.handle_message(body.message.strip(), session_id=body.session_id)


# --- Campaigns & posts -----------------------------------------------------------------

@app.get("/api/campaigns")
def list_campaigns() -> list[dict]:
    return get_store().list_campaigns()


@app.get("/api/campaigns/{campaign_id}")
def get_campaign(campaign_id: str) -> dict:
    c = get_store().get_campaign(campaign_id)
    if c is None:
        raise HTTPException(404, "unknown campaign")
    return c


@app.patch("/api/posts/{post_id}")
def reschedule(post_id: str, body: RescheduleIn) -> dict:
    post = _post_or_404(post_id)
    if post["status"] not in ("awaiting_approval", "scheduled"):
        raise HTTPException(409, f"can't reschedule a post that is {post['status']}")
    try:
        local = datetime.combine(date.fromisoformat(body.date), time.fromisoformat(body.time), _tz())
    except ValueError:
        raise HTTPException(400, "date must be YYYY-MM-DD and time HH:MM")
    if local < datetime.now(_tz()) + MIN_LEAD:
        raise HTTPException(400, "that time is in the past — pick at least a minute from now")
    return get_store().update_post(post_id, scheduled_at=local.astimezone(timezone.utc).isoformat())


@app.post("/api/posts/{post_id}/approve")
def approve(post_id: str) -> dict:
    post = _post_or_404(post_id)
    if post["status"] != "awaiting_approval":
        raise HTTPException(409, f"post is already {post['status']}")
    if datetime.fromisoformat(post["scheduled_at"]) < datetime.now(timezone.utc):
        raise HTTPException(409, "its time has passed — change the time first, or use Publish now")
    return get_store().update_post(post_id, status="scheduled", error=None)


@app.post("/api/posts/{post_id}/unapprove")
def unapprove(post_id: str) -> dict:
    post = _post_or_404(post_id)
    if post["status"] != "scheduled":
        raise HTTPException(409, f"post is {post['status']}")
    return get_store().update_post(post_id, status="awaiting_approval")


@app.post("/api/campaigns/{campaign_id}/approve")
def approve_all(campaign_id: str) -> dict:
    c = get_campaign(campaign_id)
    now = datetime.now(timezone.utc)
    approved, skipped = [], []
    for p in c["posts"]:
        if p["status"] == "awaiting_approval" and datetime.fromisoformat(p["scheduled_at"]) > now:
            get_store().update_post(p["id"], status="scheduled", error=None)
            approved.append(p["id"])
        elif p["status"] == "awaiting_approval":
            skipped.append(p["id"])
    return {"approved": approved, "skipped_past_due": skipped}


@app.post("/api/posts/{post_id}/publish-now")
def publish_now(post_id: str) -> dict:
    """Approve and publish immediately, ignoring the scheduled time. For testing."""
    _post_or_404(post_id)
    result = scheduler.publish_post(post_id, from_statuses=("awaiting_approval", "scheduled"))
    if result is None:
        raise HTTPException(409, "post is already publishing or published")
    return result


@app.get("/media/{post_id}.jpg")
def media(post_id: str):
    post = _post_or_404(post_id)
    if not post.get("media_path") or not Path(post["media_path"]).exists():
        raise HTTPException(404, "no image")
    return FileResponse(post["media_path"], media_type="image/jpeg")
