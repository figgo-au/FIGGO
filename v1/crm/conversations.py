"""Conversations: one thread with one person on one channel, and its messages.

Status is the inbox's to-do list:
- ai_active     the AI front desk is handling it
- needs_human   the AI handed over (asked for a person, ready to book, unhappy...). The AI keeps
                answering if they write again, but a person should pick it up
- human_active  a person took over; the AI stays quiet until handed back
- closed        done; a new message from the customer reopens it
"""

from __future__ import annotations

from datetime import timedelta

from core import clock
from crm import activity
from crm.repo import Repo
from crm.tables import CONTACTS, CONVERSATIONS, MESSAGES

STATUSES = ("ai_active", "needs_human", "human_active", "closed")
WINDOW = timedelta(hours=24)       # Instagram / Messenger / WhatsApp free-reply window
CHANNELS_WITH_WINDOW = ("instagram_dm", "facebook_dm", "whatsapp")


def get(repo: Repo, conversation_id: str) -> dict | None:
    return repo.get(CONVERSATIONS, conversation_id)


def find(repo: Repo, *, channel: str, external_id: str) -> dict | None:
    rows = repo.list(CONVERSATIONS, {"channel": channel, "external_id": external_id}, limit=1)
    return rows[0] if rows else None


def by_token(repo: Repo, token: str) -> dict | None:
    if not token:
        return None
    rows = repo.list(CONVERSATIONS, {"public_token": token}, limit=1)
    return rows[0] if rows else None


def start(repo: Repo, *, contact_id: str, channel: str, external_id: str | None = None,
          connection_id: str | None = None, public_token: str | None = None, is_test: bool = False,
          greeting: str | None = None, is_sample: bool = False) -> dict:
    conv = repo.insert(CONVERSATIONS, {
        "contact_id": contact_id, "channel": channel, "external_id": external_id,
        "connection_id": connection_id, "public_token": public_token, "is_test": is_test,
        "is_sample": is_sample,
    })
    if greeting:
        repo.insert(MESSAGES, {"conversation_id": conv["id"], "direction": "out", "author": "ai",
                               "body": greeting, "delivery": "stored", "meta": {"greeting": True},
                               "is_sample": is_sample})
    return conv


def messages(repo: Repo, conversation_id: str, *, limit: int = 500) -> list[dict]:
    return repo.list(MESSAGES, {"conversation_id": conversation_id}, order="at", limit=limit)


def add_inbound(repo: Repo, conv: dict, body: str, *, external_id: str | None = None,
                at: str | None = None, meta: dict | None = None) -> dict:
    at = at or clock.iso(clock.now_utc())
    msg = repo.insert(MESSAGES, {"conversation_id": conv["id"], "direction": "in", "author": "customer",
                                 "body": body[:4000], "external_id": external_id, "at": at,
                                 "meta": meta or {}, "is_sample": conv.get("is_sample", False)})
    fields = {"last_inbound_at": at, "next_followup_at": None}
    if conv["channel"] in CHANNELS_WITH_WINDOW:
        fields["window_expires_at"] = clock.iso(clock.parse(at) + WINDOW)
    if conv["status"] == "closed":
        fields.update(status="ai_active", closed_at=None)
    repo.update(CONVERSATIONS, conv["id"], **fields)
    preview = body.strip().replace("\n", " ")
    activity.log(repo, kind="message_in", contact_id=conv["contact_id"], actor="customer",
                 summary=f"“{preview[:140]}{'…' if len(preview) > 140 else ''}”", ref_type="conversation",
                 ref_id=conv["id"], at=at, is_sample=conv.get("is_sample", False),
                 payload={"channel": conv["channel"]})
    return msg


def add_outbound(repo: Repo, conv: dict, body: str, *, author: str, delivery: str,
                 external_id: str | None = None, error: str | None = None, meta: dict | None = None,
                 at: str | None = None) -> dict:
    at = at or clock.iso(clock.now_utc())
    msg = repo.insert(MESSAGES, {"conversation_id": conv["id"], "direction": "out", "author": author,
                                 "body": body[:4000], "external_id": external_id, "delivery": delivery,
                                 "error": error, "at": at, "meta": meta or {},
                                 "is_sample": conv.get("is_sample", False)})
    repo.update(CONVERSATIONS, conv["id"], last_outbound_at=at)
    preview = body.strip().replace("\n", " ")
    who = "AI" if author == "ai" else "You" if author == "staff" else "System"
    activity.log(repo, kind="message_out", contact_id=conv["contact_id"], actor=author if author in ("ai", "staff") else "system",
                 summary=f"{who} replied: “{preview[:120]}{'…' if len(preview) > 120 else ''}”",
                 ref_type="conversation", ref_id=conv["id"], at=at, is_sample=conv.get("is_sample", False))
    return msg


def set_status(repo: Repo, conversation_id: str, status: str, *, actor: str = "staff") -> dict:
    if status not in STATUSES:
        raise ValueError(f"unknown status {status!r}")
    conv = repo.get(CONVERSATIONS, conversation_id)
    if conv is None:
        raise KeyError(conversation_id)
    fields: dict = {"status": status}
    if status == "closed":
        fields.update(closed_at=clock.iso(clock.now_utc()), next_followup_at=None)
    if status == "human_active":
        fields.update(next_followup_at=None)
    if status == "ai_active":
        fields.update(ai_enabled=True)
    return repo.update(CONVERSATIONS, conversation_id, **fields)


def can_reply_free(conv: dict) -> bool:
    """Inside the platform's 24-hour window (or a channel without one)."""
    if conv["channel"] not in CHANNELS_WITH_WINDOW:
        return True
    expires = conv.get("window_expires_at")
    return bool(expires) and clock.parse(expires) > clock.now_utc()


def contact_of(repo: Repo, conv: dict) -> dict | None:
    return repo.get(CONTACTS, conv["contact_id"])

MESSAGES_TABLE = MESSAGES
