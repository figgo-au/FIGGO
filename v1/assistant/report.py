"""After a conversation or a call: a short report for the team, and the lead's verdict.

Ported from v0/agent/report.py (the classification demoed on 4 Sep): highly probable /
needs follow-up / rejected. Two changes for the current models: the answer comes back as
structured output (output_config.format) because Opus 5.5 and Sonnet 5.5 refuse a forced
tool_choice; and it runs on the front desk's model at low effort, since it's a read-and-
summarise job. The mapping stays defensive: an unexpected label becomes "unclassified" and
an empty or failed run never breaks the conversation it describes.
"""

from __future__ import annotations

import logging
import threading

import config
from assistant import spend
from core import claude
from crm import activity, contacts
from crm.repo import Repo
from crm import tables
from crm.tables import CONTACTS, CONVERSATIONS

log = logging.getLogger(__name__)

CLASSIFICATIONS = ("highly_probable", "needs_follow_up", "rejected")
INTENTS = ("booking", "enquiry", "buying", "selling", "renting", "complaint", "support", "message", "other")

SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string", "description": "One or two sentences for the team."},
        "reason_for_contact": {"type": "string"},
        "intent": {"type": "string", "enum": list(INTENTS)},
        "key_details": {"type": "array", "items": {"type": "string"}},
        "classification": {"type": "string", "enum": list(CLASSIFICATIONS)},
        "classification_reason": {"type": "string"},
        "recommended_next_action": {"type": "string"},
        "language": {"type": "string", "description": "ISO 639-1 code of the language the customer used."},
        "customer_name": {"type": "string", "description": "Empty if not given."},
        "customer_phone": {"type": "string", "description": "Empty if not given."},
    },
    "required": ["summary", "reason_for_contact", "intent", "key_details", "classification",
                 "classification_reason", "recommended_next_action", "language", "customer_name",
                 "customer_phone"],
    "additionalProperties": False,
}

SYSTEM = """You review a conversation between a small business's AI front desk and a customer, and write a short report for the business's staff.

Classify the lead:
- highly_probable: clear intent to buy, book, sell, rent or go ahead soon, and reachable (gave a name and a way to contact them, or booked).
- needs_follow_up: interested but undecided, missing details, asked something the AI couldn't answer, or the conversation was cut short or too brief to judge.
- rejected: not a fit -- outside the service area, wants something the business doesn't do, spam, a wrong number, or said they're not interested.

Only use facts stated in the conversation. Don't guess details that weren't given; leave them empty. The summary and next action are for a busy owner: concrete and short."""


def _lines(messages: list[dict]) -> str:
    out = []
    for m in messages:
        who = {"customer": "Customer", "ai": "AI", "staff": "Staff", "system": "Note"}.get(m.get("author"), "?")
        out.append(f"{who}: {m.get('body', '').strip()}")
    return "\n".join(out)


def generate(repo: Repo, messages: list[dict], *, channel: str) -> dict | None:
    """The report for these messages, or None (too short, over the limit, or the call failed)."""
    if not any(m.get("author") == "customer" and m.get("body", "").strip() for m in messages):
        return None
    allowed, _ = spend.allowed(repo)
    if not allowed:
        return None
    try:
        found, usage = claude.structured(
            system=SYSTEM, schema=SCHEMA, model=config.ASSISTANT_MODEL, effort="low", max_tokens=3000,
            content=f"Channel: {channel}\n\n<conversation>\n{_lines(messages)[-12000:]}\n</conversation>")
    except Exception as exc:
        log.warning("report failed: %s", type(exc).__name__)
        return None
    spend.record(repo, usage.cost_usd(config.ASSISTANT_MODEL))
    if found.get("classification") not in CLASSIFICATIONS:
        found["classification"] = "unclassified"
    if found.get("intent") not in INTENTS:
        found["intent"] = "other"
    found["key_details"] = [str(d)[:300] for d in (found.get("key_details") or [])][:10]
    return found


def apply(repo: Repo, report: dict, *, contact_id: str, conversation_id: str | None = None,
          call_id: str | None = None) -> None:
    """File the report: on the conversation (or call), on the contact, and on the timeline."""
    fields = {"summary": report["summary"][:1000], "report": report, "classification": report["classification"],
              "intent": report.get("intent"), "language": (report.get("language") or "")[:8] or None}
    if conversation_id:
        repo.update(CONVERSATIONS, conversation_id, **fields)
    if call_id:
        repo.update(tables.CALLS, call_id, summary=fields["summary"], report=report,
                    classification=report["classification"], language=fields["language"])
    contact = repo.get(CONTACTS, contact_id)
    if contact is None:
        return
    contacts.fill_gaps(repo, contact, name=report.get("customer_name") or None,
                       phone=report.get("customer_phone") or None, language=fields["language"])
    contacts.classify(repo, contact_id, report["classification"], actor="ai")
    if report["classification"] == "highly_probable":
        contacts.advance(repo, contact_id, "qualified", actor="ai")
    activity.log(repo, kind="classified", contact_id=contact_id, actor="ai",
                 summary=f"AI summary: {report['summary']}"[:500],
                 ref_type="conversation" if conversation_id else ("call" if call_id else None),
                 ref_id=conversation_id or call_id,
                 payload={"next_action": report.get("recommended_next_action"),
                          "classification": report["classification"], "intent": report.get("intent")})


# Reports run after the reply has gone, so a customer never waits on one. Tests run them inline.
INLINE = False


def run_later(fn, *args, **kwargs) -> None:
    if INLINE:
        fn(*args, **kwargs)
        return
    def safe():
        try:
            fn(*args, **kwargs)
        except Exception:
            log.exception("background report failed")
    threading.Thread(target=safe, name="ai-report", daemon=True).start()
