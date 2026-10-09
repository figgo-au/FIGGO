"""One door for every inbound message: web chat, the in-app simulator, Instagram/Facebook/
WhatsApp through Zernio (polled or by webhook).

    message arrives -> file the person (contact) -> file the thread (conversation) -> store
    the message -> maybe let the AI reply -> send the reply the channel's way -> report

Idempotent on the provider's message id, so a webhook delivered twice or a poll that
overlaps the last one never creates a duplicate message or a second AI reply.
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass

from assistant import engine, prompts
from assistant import report as ai_report
from business.profile import get_profile
from channels import get_messenger
from channels.base import SendResult
from core import clock
from crm import activity, contacts, conversations, settings
from crm.repo import Repo
from crm.tables import CONTACTS, CONVERSATIONS, MESSAGES

log = logging.getLogger(__name__)

STOP_WORDS = {"stop", "unsubscribe", "stop all", "opt out", "optout", "cancel messages"}
STOP_REPLY = "You won't get any more automated messages from us. Reply START if you change your mind."
START_WORDS = {"start", "unstop"}

# One AI turn at a time per conversation: two quick messages from the same person must not
# run two turns on the same transcript at once. (Single process; see docs/CRM.md.)
_locks: dict[str, threading.Lock] = {}
_locks_guard = threading.Lock()


def _lock_for(conversation_id: str) -> threading.Lock:
    with _locks_guard:
        return _locks.setdefault(conversation_id, threading.Lock())


@dataclass
class Result:
    conversation: dict
    inbound: dict | None
    reply: dict | None
    duplicate: bool = False
    events: list | None = None


def ensure_conversation(repo: Repo, *, channel: str, contact: dict, external_id: str | None = None,
                        connection_id: str | None = None, public_token: str | None = None,
                        is_test: bool = False, greet: bool = False) -> dict:
    conv = None
    if external_id:
        conv = conversations.find(repo, channel=channel, external_id=external_id)
    if conv is None and public_token:
        conv = conversations.by_token(repo, public_token)
    if conv is not None:
        return conv
    greeting = None
    if greet:
        greeting = prompts.greeting(get_profile(repo.business_id), settings.get(repo), channel=channel)
    return conversations.start(repo, contact_id=contact["id"], channel=channel, external_id=external_id,
                               connection_id=connection_id, public_token=public_token, is_test=is_test,
                               greeting=greeting)


def handle_inbound(repo: Repo, *, channel: str, text: str, conversation: dict | None = None,
                   external_conversation_id: str | None = None, external_user_id: str | None = None,
                   display_name: str | None = None, external_message_id: str | None = None,
                   phone: str | None = None, at: str | None = None, connection: dict | None = None,
                   source: str | None = None, source_ref: dict | None = None, is_test: bool = False,
                   allow_ai: bool = True) -> Result:
    text = (text or "").strip()
    if external_message_id and repo.list(MESSAGES, {"external_id": external_message_id}, limit=1):
        conv = conversation or conversations.find(repo, channel=channel, external_id=external_conversation_id or "")
        return Result(conv or {}, None, None, duplicate=True)

    if conversation is None:
        contact, _ = contacts.find_or_create(
            repo, channel=channel, external_id=external_user_id, display_name=display_name, phone=phone,
            source=source or channel, source_ref=source_ref, vertical=get_profile(repo.business_id).get("industry"))
        conversation = ensure_conversation(repo, channel=channel, contact=contact,
                                           external_id=external_conversation_id,
                                           connection_id=(connection or {}).get("id"), is_test=is_test)
    inbound = conversations.add_inbound(repo, conversation, text or "(attachment)", external_id=external_message_id,
                                        at=at, meta={"display_name": display_name} if display_name else None)
    conversation = repo.get(CONVERSATIONS, conversation["id"])

    lowered = text.lower().strip(" .!")
    if lowered in STOP_WORDS:
        return _opt_out(repo, conversation, inbound, connection)
    if lowered in START_WORDS:
        repo.update(CONTACTS, conversation["contact_id"], opted_out_at=None)
        activity.log(repo, kind="consent", contact_id=conversation["contact_id"], actor="customer",
                     summary="Asked to receive messages again")

    if not allow_ai or not _ai_should_reply(repo, conversation, connection):
        return Result(conversation, inbound, None)

    with _lock_for(conversation["id"]):
        conversation = repo.get(CONVERSATIONS, conversation["id"])
        transcript = list(conversation.get("ai_transcript") or [])
        reply = engine.respond(repo, contact_id=conversation["contact_id"], channel=channel, transcript=transcript,
                               inbound=text, conversation_id=conversation["id"])
        fields = {"ai_transcript": engine.serialize(transcript),
                  "cost_usd": round(float(conversation.get("cost_usd") or 0) + reply.cost_usd, 4)}
        repo.update(CONVERSATIONS, conversation["id"], **fields)
        conversation = repo.get(CONVERSATIONS, conversation["id"])
        sent = deliver(repo, conversation, reply.text, author="ai", connection=connection)

    contacts.advance(repo, conversation["contact_id"], "contacted", actor="ai")
    if sent is not None and not reply.fallback:
        from crm import followups
        followups.schedule_after_ai_reply(repo, repo.get(CONVERSATIONS, conversation["id"]), reply.text)
    booked = any(e["type"] == "booked" for e in reply.events)
    escalated = any(e["type"] == "escalated" for e in reply.events)
    if booked and not escalated:
        # A booking always goes to a person to confirm, whether or not the model thought to
        # hand over. The booking itself already rang the bell, so no second notification.
        current = repo.get(CONVERSATIONS, conversation["id"])
        if current["status"] == "ai_active":
            repo.update(CONVERSATIONS, conversation["id"], status="needs_human", escalation_reason="booked",
                        escalated_at=clock.iso(clock.now_utc()))
    if booked or escalated:
        ai_report.run_later(summarise, repo.business_id, conversation["id"])
    return Result(repo.get(CONVERSATIONS, conversation["id"]), inbound, sent, events=reply.events)


def _ai_should_reply(repo: Repo, conv: dict, connection: dict | None) -> bool:
    if not conv.get("ai_enabled", True) or conv["status"] == "human_active":
        return False
    contact = repo.get(CONTACTS, conv["contact_id"]) or {}
    if contact.get("opted_out_at") and conv["channel"] != "web_chat":
        return False          # they said STOP: no automated replies until they say START
    if conv["channel"] == "web_chat" or conv.get("is_test"):
        return True
    return bool(connection and connection.get("auto_reply"))


def deliver(repo: Repo, conv: dict, text: str, *, author: str, connection: dict | None = None,
            meta: dict | None = None) -> dict:
    """Store a reply and send it the conversation's way. Web chat and test threads are
    stored only (the visitor's page fetches them). Outside a platform's 24-hour window the
    send isn't attempted: it's recorded as not_permitted so a person can follow up."""
    if conv["channel"] == "web_chat" or conv.get("is_test"):
        result = SendResult("stored")
    elif not conversations.can_reply_free(conv):
        result = SendResult("not_permitted", error="outside the platform's 24-hour reply window")
    else:
        try:
            result = get_messenger().send(conv, text, connection=connection)
        except Exception as exc:                 # a provider outage is a failed send, not a crash
            log.warning("send failed: %s", type(exc).__name__)
            result = SendResult("failed", error=str(exc)[:300])
    return conversations.add_outbound(repo, conv, text, author=author, delivery=result.delivery,
                                      external_id=result.external_id, error=result.error, meta=meta)


def _opt_out(repo: Repo, conv: dict, inbound: dict, connection: dict | None) -> Result:
    contact = repo.get(CONTACTS, conv["contact_id"])
    if contact.get("marketing_consent"):
        contacts.update(repo, contact["id"], {"marketing_consent": False}, actor="customer")
    else:
        repo.update(CONTACTS, contact["id"], opted_out_at=clock.iso(clock.now_utc()))
        activity.log(repo, kind="consent", contact_id=contact["id"], actor="customer",
                     summary="Asked not to receive automated messages")
    repo.update(CONVERSATIONS, conv["id"], next_followup_at=None)
    sent = deliver(repo, conv, STOP_REPLY, author="system", connection=connection)
    return Result(repo.get(CONVERSATIONS, conv["id"]), inbound, sent)


def staff_reply(repo: Repo, conversation_id: str, text: str, *, connection: dict | None = None) -> dict:
    """A person answering from the inbox. Taking part means taking over: the AI goes quiet."""
    conv = repo.get(CONVERSATIONS, conversation_id)
    if conv is None:
        raise KeyError(conversation_id)
    text = (text or "").strip()
    if not text:
        raise ValueError("a reply needs some text")
    conversations.set_status(repo, conversation_id, "human_active")
    conv = repo.get(CONVERSATIONS, conversation_id)
    return deliver(repo, conv, text[:4000], author="staff", connection=connection)


def summarise(business_id: str, conversation_id: str) -> dict | None:
    """Write (or rewrite) the AI report for a conversation and file it."""
    from crm.repo import for_business
    repo = for_business(business_id)
    conv = repo.get(CONVERSATIONS, conversation_id)
    if conv is None:
        return None
    rep = ai_report.generate(repo, conversations.messages(repo, conversation_id), channel=conv["channel"])
    if rep:
        ai_report.apply(repo, rep, contact_id=conv["contact_id"], conversation_id=conversation_id)
    return rep
