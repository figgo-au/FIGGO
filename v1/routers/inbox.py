"""The inbox: every conversation from every channel, the AI's knowledge base, and the
"test as a customer" simulator. Signed-in only (mounted on the app; nothing here is public)."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from assistant import spend
from business.profile import get_profile
from channels import ingest
from core import clock
from crm import contacts, conversations, knowledge
from crm.phone import display
from crm.repo import current
from crm.tables import BOOKINGS, CONNECTIONS, CONTACTS, CONVERSATIONS, MESSAGES
from routers.crm import errors

router = APIRouter()


def _connection(repo, conv: dict) -> dict | None:
    return repo.get(CONNECTIONS, conv["connection_id"]) if conv.get("connection_id") else None


def _row(repo, conv: dict, contact_cache: dict) -> dict:
    cid = conv["contact_id"]
    if cid not in contact_cache:
        contact_cache[cid] = repo.get(CONTACTS, cid) or {}
    c = contact_cache[cid]
    last = repo.list(MESSAGES, {"conversation_id": conv["id"]}, order="-at", limit=1)
    out = {k: v for k, v in conv.items() if k != "ai_transcript"}
    out["contact"] = {"id": cid, "name": c.get("name"), "phone_display": display(c.get("phone_e164")),
                      "stage": c.get("stage"), "classification": c.get("classification")}
    out["last_message"] = ({"body": last[0]["body"][:160], "author": last[0]["author"], "at": last[0]["at"]}
                           if last else None)
    out["can_reply_free"] = conversations.can_reply_free(conv)
    return out


@router.get("/api/conversations")
def list_conversations(status: str | None = None, channel: str | None = None, q: str = "",
                       include_tests: bool = True, contact_id: str | None = None,
                       limit: int = Query(100, ge=1, le=300)) -> dict:
    repo = current()
    where: dict = {}
    if contact_id:
        where["contact_id"] = contact_id
    if status == "open":
        where["status__in"] = ["ai_active", "needs_human", "human_active"]
    elif status:
        where["status"] = status
    if channel:
        where["channel"] = channel
    if not include_tests:
        where["is_test"] = False
    rows = repo.list(CONVERSATIONS, where, order="-updated_at", limit=limit)
    cache: dict = {}
    out = [_row(repo, c, cache) for c in rows]
    if q.strip():
        needle = q.strip().lower()
        out = [r for r in out if needle in (r["contact"]["name"] or "").lower()
               or needle in (r["last_message"] or {}).get("body", "").lower()]
    counts = {s: repo.count(CONVERSATIONS, {"status": s}) for s in conversations.STATUSES}
    return {"conversations": out, "counts": counts}


@router.get("/api/conversations/{conversation_id}")
def get_conversation(conversation_id: str) -> dict:
    repo = current()
    conv = conversations.get(repo, conversation_id)
    if conv is None:
        raise HTTPException(404, "unknown conversation")
    contact = repo.get(CONTACTS, conv["contact_id"]) or {}
    bookings = repo.list(BOOKINGS, {"contact_id": conv["contact_id"], "status": "confirmed",
                                    "ends_at__gt": clock.iso(clock.now_utc())}, order="starts_at", limit=5)
    return {**_row(repo, conv, {conv["contact_id"]: contact}),
            "messages": conversations.messages(repo, conversation_id),
            "contact_detail": {**contact, "phone_display": display(contact.get("phone_e164"))},
            "upcoming_bookings": bookings}


class ReplyIn(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


@router.post("/api/conversations/{conversation_id}/reply")
def reply(conversation_id: str, body: ReplyIn) -> dict:
    repo = current()
    with errors():
        conv = conversations.get(repo, conversation_id)
        if conv is None:
            raise KeyError(conversation_id)
        msg = ingest.staff_reply(repo, conversation_id, body.text, connection=_connection(repo, conv))
    return msg


@router.post("/api/conversations/{conversation_id}/takeover")
def take_over(conversation_id: str) -> dict:
    with errors():
        return conversations.set_status(current(), conversation_id, "human_active")


@router.post("/api/conversations/{conversation_id}/handback")
def hand_back(conversation_id: str) -> dict:
    with errors():
        return conversations.set_status(current(), conversation_id, "ai_active")


@router.post("/api/conversations/{conversation_id}/close")
def close(conversation_id: str) -> dict:
    with errors():
        return conversations.set_status(current(), conversation_id, "closed")


@router.post("/api/conversations/{conversation_id}/summarise")
def summarise(conversation_id: str) -> dict:
    repo = current()
    if conversations.get(repo, conversation_id) is None:
        raise HTTPException(404, "unknown conversation")
    rep = ingest.summarise(repo.business_id, conversation_id)
    if rep is None:
        raise HTTPException(409, "Nothing to summarise yet, or the AI is unavailable right now.")
    return rep


# --- "Test as a customer" ----------------------------------------------------------------------

class SimulateIn(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    conversation_id: str | None = None
    channel: str = "instagram_dm"
    name: str | None = Field(default=None, max_length=80)


@router.post("/api/simulator/messages")
def simulate(body: SimulateIn) -> dict:
    """Write to your own front desk as if you were a customer on Instagram/WhatsApp/web chat.
    The thread is marked as a test and nothing is ever sent outside the app."""
    repo = current()
    if body.channel not in ("instagram_dm", "facebook_dm", "whatsapp", "web_chat"):
        raise HTTPException(400, "unknown channel")
    with errors():
        if body.conversation_id:
            conv = conversations.get(repo, body.conversation_id)
            if conv is None or not conv.get("is_test"):
                raise KeyError(body.conversation_id)
        else:
            persona = (body.name or "Test customer").strip()
            contact = contacts.create(repo, name=f"{persona} (test)", source=body.channel, actor="staff",
                                      vertical=get_profile(repo.business_id).get("industry"))
            conv = conversations.start(repo, contact_id=contact["id"], channel=body.channel, is_test=True)
        result = ingest.handle_inbound(repo, channel=conv["channel"], text=body.text, conversation=conv, is_test=True)
    return get_conversation(result.conversation["id"])


# --- Knowledge base -----------------------------------------------------------------------------

class KnowledgeIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=knowledge.MAX_BODY)
    category: str | None = None


class KnowledgePatch(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    body: str | None = Field(default=None, max_length=knowledge.MAX_BODY)
    active: bool | None = None


@router.get("/api/knowledge")
def list_knowledge() -> dict:
    repo = current()
    return {"items": knowledge.items(repo, active_only=False),
            "starters": knowledge.starter_questions(get_profile(repo.business_id).get("industry")),
            "spent_today_usd": round(spend.spent_today(repo), 4)}


@router.post("/api/knowledge")
def add_knowledge(body: KnowledgeIn) -> dict:
    with errors():
        return knowledge.add(current(), title=body.title, body=body.body, category=body.category)


@router.patch("/api/knowledge/{item_id}")
def patch_knowledge(item_id: str, body: KnowledgePatch) -> dict:
    with errors():
        return knowledge.update(current(), item_id, body.model_dump(exclude_unset=True))
