"""Follow-ups: when a customer goes quiet after the AI asked them something.

Instagram, Facebook and WhatsApp only allow a business to message within 24 hours of the
customer's last message, so the schedule fits inside that: a gentle nudge after about four
hours, a last one after about twenty, then nothing automated -- a person gets a task to call
instead. Never after STOP, never once a person has taken over or the lead has booked.
"""

from __future__ import annotations

from datetime import timedelta

from core import clock
from crm import activity, conversations, settings
from crm.repo import Repo
from crm.tables import CONTACTS, CONVERSATIONS

DM_CHANNELS = ("instagram_dm", "facebook_dm", "whatsapp")
MAX_FOLLOWUPS = 2

_TEMPLATES = {
    "en": ["Just checking in{name}: happy to answer anything else, or find you a time that suits.",
           "Last nudge from me{name}! If now's not the right time, no worries. Just message whenever you're ready."],
    "hi": ["नमस्ते{name}, बस पूछना चाहते थे: क्या मैं किसी और चीज़ में मदद कर सकता हूँ, या आपके लिए कोई समय बुक कर दूँ?",
           "आखिरी बार याद दिला रहे हैं{name}! अभी सही समय नहीं है तो कोई बात नहीं, जब चाहें message करें।"],
    "pa": ["ਸਤ ਸ੍ਰੀ ਅਕਾਲ{name}, ਬੱਸ ਪੁੱਛਣਾ ਸੀ: ਕੀ ਮੈਂ ਹੋਰ ਕੋਈ ਮਦਦ ਕਰ ਸਕਦਾ ਹਾਂ, ਜਾਂ ਤੁਹਾਡੇ ਲਈ ਸਮਾਂ ਬੁੱਕ ਕਰ ਦਿਆਂ?",
           "ਆਖਰੀ ਯਾਦ-ਦਹਾਨੀ{name}! ਜੇ ਹੁਣ ਸਮਾਂ ਨਹੀਂ ਤਾਂ ਕੋਈ ਗੱਲ ਨਹੀਂ, ਜਦੋਂ ਮਰਜ਼ੀ message ਕਰੋ।"],
}


def schedule_after_ai_reply(repo: Repo, conv: dict, reply_text: str) -> None:
    """After the AI asks a DM customer something, book the first nudge."""
    if conv["channel"] not in DM_CHANNELS or conv.get("is_test") or "?" not in reply_text:
        return
    conf = settings.get(repo)["followups"]
    if not conf.get("enabled", True):
        return
    contact = repo.get(CONTACTS, conv["contact_id"]) or {}
    if contact.get("stage") in ("booked", "won", "lost") or contact.get("opted_out_at"):
        return
    due = clock.now_utc() + timedelta(hours=float(conf.get("first_after_hours", 4)))
    repo.update(CONVERSATIONS, conv["id"], next_followup_at=clock.iso(due), followups_sent=0)


def text_for(contact: dict, n: int) -> str:
    lang = (contact.get("language") or "en")[:2]
    templates = _TEMPLATES.get(lang, _TEMPLATES["en"])
    first = (contact.get("name") or "").split(" ")[0]
    name = f" {first}" if first and first not in ("Unknown", "Website") and "(test)" not in (contact.get("name") or "") else ""
    return templates[min(n, len(templates) - 1)].format(name=name)


def run_due(repo: Repo, conv: dict, connection: dict | None) -> str:
    """Send (or retire) one due follow-up. Returns what happened, for the worker's log."""
    from channels import ingest
    fresh = repo.get(CONVERSATIONS, conv["id"])
    if fresh is None or not fresh.get("next_followup_at"):
        return "gone"
    stop = {"next_followup_at": None}
    if fresh["status"] != "ai_active" or not fresh.get("ai_enabled", True):
        repo.update(CONVERSATIONS, conv["id"], **stop)
        return "not ai"
    if fresh.get("last_inbound_at") and fresh.get("last_outbound_at") and \
            clock.parse(fresh["last_inbound_at"]) > clock.parse(fresh["last_outbound_at"]):
        repo.update(CONVERSATIONS, conv["id"], **stop)
        return "they replied"
    contact = repo.get(CONTACTS, fresh["contact_id"]) or {}
    sent = int(fresh.get("followups_sent") or 0)
    if contact.get("opted_out_at") or contact.get("stage") in ("booked", "won", "lost") or sent >= MAX_FOLLOWUPS \
            or not conversations.can_reply_free(fresh):
        repo.update(CONVERSATIONS, conv["id"], **stop)
        if not conversations.can_reply_free(fresh) and contact.get("stage") not in ("booked", "won", "lost"):
            activity.notify(repo, kind="follow_up", title=f"{contact.get('name') or 'A customer'} went quiet",
                            body="The 24-hour reply window has closed. Give them a call or text if it's worth following up.",
                            ref_type="conversation", ref_id=fresh["id"], contact_id=fresh["contact_id"])
        return "retired"
    msg = ingest.deliver(repo, fresh, text_for(contact, sent), author="ai", connection=connection)
    activity.log(repo, kind="follow_up", contact_id=fresh["contact_id"], actor="ai",
                 summary=f"Automatic follow-up {sent + 1} sent", ref_type="conversation", ref_id=fresh["id"])
    conf = settings.get(repo)["followups"]
    nxt = None
    if sent + 1 < MAX_FOLLOWUPS and fresh.get("last_inbound_at"):
        second = clock.parse(fresh["last_inbound_at"]) + timedelta(hours=float(conf.get("second_after_hours", 20)))
        expires = clock.parse(fresh["window_expires_at"]) if fresh.get("window_expires_at") else None
        if expires is None or second < expires - timedelta(minutes=30):
            nxt = clock.iso(max(second, clock.now_utc() + timedelta(hours=1)))
    repo.update(CONVERSATIONS, conv["id"], followups_sent=sent + 1, next_followup_at=nxt)
    return f"sent ({msg['delivery']})"
