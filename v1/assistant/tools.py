"""The AI front desk's tools: everything it can actually do, and nothing more.

Each tool exists because the model can't do the thing alone (CLAUDE.md's rule): read the
real calendar, book a slot, write to the CRM, hand over to a person. None of them takes a
contact id or a business id -- those come from the context the engine builds for this one
conversation, so no message, however it's worded, can make the AI read or change someone
else's record. Inputs are checked in code; a bad input comes back as a tool error the model
can correct, never an exception that kills the reply.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time

from core import clock
from core.claude import ToolReply
from crm import activity, contacts, scheduling
from crm.repo import Repo
from crm.tables import CONTACTS, CONVERSATIONS


@dataclass
class AssistantContext:
    repo: Repo
    contact_id: str
    channel: str                       # web_chat | instagram_dm | facebook_dm | whatsapp | voice
    style: str = "chat"                # chat | voice
    conversation_id: str | None = None
    call_id: str | None = None
    conf: dict = field(default_factory=dict)
    profile: dict = field(default_factory=dict)
    events: list[dict] = field(default_factory=list)   # what this turn did, for the caller
    include_samples: bool = True       # sample listings/answers: demo and test threads only

    @property
    def created_via(self) -> str:
        return "ai_voice" if self.style == "voice" else "ai_chat"


_KIND_HELP = "Booking type id, one of the ids listed in 'What customers can book' (e.g. inspection, appointment, callback)."

CHECK_AVAILABILITY = {
    "name": "check_availability",
    "description": ("Find free times for a booking type. Returns up to 8 options with a slot reference "
                    "each. Offer the customer two or three, in their words; never offer a time that isn't "
                    "in this list."),
    "input_schema": {
        "type": "object",
        "properties": {
            "kind": {"type": "string", "description": _KIND_HELP},
            "day": {"type": "string", "description": "Optional local date YYYY-MM-DD to start from (default: today)."},
            "part_of_day": {"type": "string", "enum": ["morning", "afternoon", "evening"],
                            "description": "Optional, if they said when suits them."},
        },
        "required": ["kind"],
        "additionalProperties": False,
    },
}

BOOK_APPOINTMENT = {
    "name": "book_appointment",
    "description": ("Book the slot the customer chose, by the exact slot reference check_availability "
                    "returned. Needs their name and a phone number (or, in a DM, at least their name). "
                    "Pass name/phone here if they just told you."),
    "input_schema": {
        "type": "object",
        "properties": {
            "slot": {"type": "string", "description": "The slot reference, e.g. inspection@20261024T0000Z."},
            "name": {"type": "string"},
            "phone": {"type": "string"},
            "notes": {"type": "string", "description": "Anything the team should know for this booking."},
        },
        "required": ["slot"],
        "additionalProperties": False,
    },
}

SAVE_CONTACT_DETAILS = {
    "name": "save_contact_details",
    "description": "Save the customer's name, phone number or email as soon as they tell you. Never overwrites details already on file.",
    "input_schema": {
        "type": "object",
        "properties": {"name": {"type": "string"}, "phone": {"type": "string"}, "email": {"type": "string"}},
        "additionalProperties": False,
    },
}

REGISTER_INTEREST = {
    "name": "register_interest",
    "description": ("Record what the customer is looking for, so the team (and alerts about new listings "
                    "or offers) can match it. Set consent_to_updates true only if they clearly agreed to "
                    "hear about new listings or offers."),
    "input_schema": {
        "type": "object",
        "properties": {
            "listing_type": {"type": "string", "enum": ["for_sale", "for_rent", "selling"],
                             "description": "Real estate only: buying, renting, or selling their own place."},
            "suburbs": {"type": "array", "items": {"type": "string"}},
            "beds_min": {"type": "integer"},
            "budget_max": {"type": "integer", "description": "Whole dollars, only if they said it."},
            "rent_max_pw": {"type": "integer", "description": "Dollars per week, only if they said it."},
            "service": {"type": "string", "description": "For other businesses: the service or product they want."},
            "notes": {"type": "string"},
            "consent_to_updates": {"type": "boolean"},
        },
        "additionalProperties": False,
    },
}

ESCALATE = {
    "name": "escalate_to_human",
    "description": ("Hand this conversation to a person at the business: they asked for one, they're "
                    "unhappy, it's urgent, you can't answer something that matters, or they're ready to go "
                    "ahead. Afterwards, tell the customer someone will be in touch."),
    "input_schema": {
        "type": "object",
        "properties": {
            "reason": {"type": "string", "enum": ["asked_for_person", "ready_to_proceed", "complaint",
                                                  "unanswered_question", "urgent", "other"]},
            "summary": {"type": "string", "description": "One or two sentences for the team: who, what they want, what's been done."},
        },
        "required": ["reason", "summary"],
        "additionalProperties": False,
    },
}

TAKE_MESSAGE = {
    "name": "take_message",
    "description": "Leave a message for the team when the customer just wants to pass something on.",
    "input_schema": {
        "type": "object",
        "properties": {"message": {"type": "string"}, "for_whom": {"type": "string"}},
        "required": ["message"],
        "additionalProperties": False,
    },
}

# Fixed order (prompt caching): new tools are appended, never interleaved.
BASE_TOOLS = [CHECK_AVAILABILITY, BOOK_APPOINTMENT, SAVE_CONTACT_DETAILS, REGISTER_INTEREST, ESCALATE, TAKE_MESSAGE]

ESCALATION_LABELS = {
    "asked_for_person": "Asked to talk to someone", "ready_to_proceed": "Ready to go ahead",
    "complaint": "Unhappy, needs a person", "unanswered_question": "Asked something the AI couldn't answer",
    "urgent": "Urgent", "other": "Needs a person", "ai_limit": "AI daily limit reached", "booked": "Booked by the AI",
}


# Real estate books inspections of a particular property, so its booking tool takes the listing.
BOOK_APPOINTMENT_REAL_ESTATE = {**BOOK_APPOINTMENT, "input_schema": {
    **BOOK_APPOINTMENT["input_schema"],
    "properties": {**BOOK_APPOINTMENT["input_schema"]["properties"],
                   "listing_id": {"type": "string", "description": "For an inspection: the listing id from search_listings."}},
}}


def tools_for(profile: dict) -> list[dict]:
    from assistant import listing_tools
    if profile.get("industry") == "real_estate":
        return [BOOK_APPOINTMENT_REAL_ESTATE if t is BOOK_APPOINTMENT else t for t in BASE_TOOLS] + listing_tools.TOOLS
    return BASE_TOOLS


def dispatch(ctx: AssistantContext, name: str, args: dict) -> ToolReply:
    handler = _HANDLERS.get(name)
    if handler is None:
        from assistant import listing_tools
        if name in listing_tools.HANDLERS:
            return listing_tools.HANDLERS[name](ctx, args)
        return ToolReply(f"Unknown tool {name}.", True)
    try:
        return handler(ctx, args)
    except (ValueError, KeyError) as exc:
        return ToolReply(f"That didn't work: {exc}", True)


def _kind_ok(ctx: AssistantContext, kind: str) -> dict | None:
    for k in ctx.conf["booking"]["kinds"]:
        if k["id"] == kind:
            return k
    return None


def _slots_text(ctx: AssistantContext, slots) -> str:
    tz = scheduling.tz_of(ctx.repo)
    return "\n".join(f"- {s.as_dict(tz)['label']} (slot: {s.token})" for s in slots)


def _check_availability(ctx: AssistantContext, a: dict) -> ToolReply:
    kind = _kind_ok(ctx, a.get("kind", ""))
    if kind is None:
        ids = ", ".join(k["id"] for k in ctx.conf["booking"]["kinds"])
        return ToolReply(f"Unknown booking type. Use one of: {ids}.", True)
    start = None
    if a.get("day"):
        try:
            start = date.fromisoformat(a["day"])
        except ValueError:
            return ToolReply("day must be YYYY-MM-DD.", True)
    slots = scheduling.free_slots(ctx.repo, kind["id"], start_day=start, days=7, conf=ctx.conf,
                                  part_of_day=a.get("part_of_day"), limit=200)
    # Spread the options so the customer has a real choice: at most two a day, at least an
    # hour apart, across several days -- not eight 15-minute steps on one morning.
    picked: list = []
    per_day: dict = {}
    tz = scheduling.tz_of(ctx.repo)
    for s in slots:
        d = s.start.astimezone(tz).date()
        same_day = per_day.get(d, [])
        if len(same_day) >= 2 or any(abs((s.start - o.start).total_seconds()) < 3600 for o in same_day):
            continue
        same_day.append(s)
        per_day[d] = same_day
        picked.append(s)
        if len(picked) >= 8:
            break
    if not picked:
        return ToolReply(f"No free {kind['label'].lower()} times in the next week{' in the ' + a['part_of_day'] if a.get('part_of_day') else ''}. "
                         "Offer to take their details so the team can find a time, or try another part of the day.")
    if not kind.get("self_book", True):
        return ToolReply("This booking type needs a person to arrange it. Take their details and escalate.", True)
    return ToolReply(f"Free {kind['label'].lower()} times:\n{_slots_text(ctx, picked)}")


def _book(ctx: AssistantContext, a: dict) -> ToolReply:
    try:
        kind_id, start = scheduling.parse_token(a.get("slot", ""))
    except ValueError:
        return ToolReply("Use the exact slot reference from check_availability.", True)
    listing = None
    if a.get("listing_id"):
        from assistant import listing_tools
        listing, problem = listing_tools.booking_listing(ctx, a["listing_id"])
        if problem:
            return ToolReply(problem, True)
    if a.get("name") or a.get("phone"):
        _save_details(ctx, {"name": a.get("name"), "phone": a.get("phone")})
    contact = ctx.repo.get(CONTACTS, ctx.contact_id)
    has_name = bool(contact.get("name")) and contact["name"] != "Unknown visitor"
    reachable = bool(contact.get("phone_e164") or contact.get("email") or ctx.channel != "web_chat")
    if not has_name:
        return ToolReply("Ask for their name first, then book.", True)
    if not reachable:
        return ToolReply("Ask for a phone number first so the team can reach them, then book.", True)
    try:
        b = scheduling.book(ctx.repo, contact_id=ctx.contact_id, kind_id=kind_id, start=start,
                            created_via=ctx.created_via, notes=a.get("notes"),
                            conversation_id=ctx.conversation_id, call_id=ctx.call_id,
                            listing_id=listing["id"] if listing else None,
                            location=listing["address"] if listing else None)
    except scheduling.SlotTaken:
        fresh = scheduling.free_slots(ctx.repo, kind_id, days=7, conf=ctx.conf, limit=4)
        return ToolReply("That time was just taken. Apologise and offer these instead:\n" + _slots_text(ctx, fresh), True)
    ctx.events.append({"type": "booked", "booking_id": b["id"]})
    tz = scheduling.tz_of(ctx.repo)
    at = f" at {listing['address']}" if listing else ""
    return ToolReply(f"Booked: {b['title']}{at} on {scheduling.label(clock.parse(b['starts_at']), tz)}. "
                     "Confirm it to the customer in one sentence. The team has been notified.")


def _save_details(ctx: AssistantContext, a: dict) -> ToolReply:
    contact = ctx.repo.get(CONTACTS, ctx.contact_id)
    updated = contacts.fill_gaps(ctx.repo, contact, name=a.get("name"), phone=a.get("phone"),
                                 email=a.get("email"), actor="ai")
    learned = [k for k in ("name", "phone_e164", "email") if updated.get(k) != contact.get(k)]
    if a.get("phone") and not updated.get("phone_e164"):
        return ToolReply("That phone number didn't look right (or belongs to another customer). Ask them to check it.", True)
    if learned:
        ctx.events.append({"type": "details", "fields": learned})
    on_file = ", ".join(f"{k.replace('_e164', '')}: {updated[k]}" for k in ("name", "phone_e164", "email") if updated.get(k))
    return ToolReply(f"Saved. On file now: {on_file or 'nothing yet'}.")


def _register_interest(ctx: AssistantContext, a: dict) -> ToolReply:
    contact = ctx.repo.get(CONTACTS, ctx.contact_id)
    interest = dict(contact.get("interest") or {})
    for key in ("listing_type", "suburbs", "beds_min", "budget_max", "rent_max_pw", "service", "notes"):
        if a.get(key) not in (None, "", []):
            interest[key] = a[key]
    fields: dict = {"interest": interest}
    if a.get("consent_to_updates") and not contact.get("marketing_consent"):
        fields.update(marketing_consent=True, consent_source=f"ai:{ctx.channel}",
                      consent_at=clock.iso(clock.now_utc()), opted_out_at=None)
    ctx.repo.update(CONTACTS, ctx.contact_id, **fields)
    if fields.get("marketing_consent"):
        activity.log(ctx.repo, kind="consent", contact_id=ctx.contact_id, actor="ai",
                     summary=f"Agreed to hear about new offers ({ctx.channel.replace('_', ' ')})")
    contacts.advance(ctx.repo, ctx.contact_id, "qualified" if a.get("listing_type") or a.get("service") else "contacted")
    ctx.events.append({"type": "interest"})
    return ToolReply("Noted.")


def _escalate(ctx: AssistantContext, a: dict) -> ToolReply:
    reason = a.get("reason") or "other"
    summary = (a.get("summary") or "").strip()[:600]
    escalate(ctx.repo, contact_id=ctx.contact_id, conversation_id=ctx.conversation_id, call_id=ctx.call_id,
             reason=reason, summary=summary, channel=ctx.channel)
    ctx.events.append({"type": "escalated", "reason": reason})
    open_now = _is_open_now(ctx)
    return ToolReply("Done: the team has been notified. " + (
        "Tell the customer someone will be in touch shortly." if open_now else
        "The business is closed right now; tell the customer someone will get back to them when it next opens."))


def _take_message(ctx: AssistantContext, a: dict) -> ToolReply:
    msg = (a.get("message") or "").strip()[:1000]
    if not msg:
        return ToolReply("The message is empty.", True)
    who = (a.get("for_whom") or "").strip()
    contact = ctx.repo.get(CONTACTS, ctx.contact_id)
    activity.log(ctx.repo, kind="note", contact_id=ctx.contact_id, actor="ai",
                 summary=f"Message{' for ' + who if who else ''}: {msg}", payload={"text": msg, "for": who})
    activity.notify(ctx.repo, kind="message", title=f"Message from {contact.get('name') or 'a customer'}",
                    body=msg, contact_id=ctx.contact_id,
                    ref_type="conversation" if ctx.conversation_id else ("call" if ctx.call_id else "contact"),
                    ref_id=ctx.conversation_id or ctx.call_id or ctx.contact_id)
    ctx.events.append({"type": "message"})
    return ToolReply("Message passed on. Tell them it's been passed on.")


def escalate(repo: Repo, *, contact_id: str, conversation_id: str | None, call_id: str | None,
             reason: str, summary: str, channel: str) -> None:
    """Hand a conversation to a person: flag it, put it on the timeline, ring the bell."""
    contact = repo.get(CONTACTS, contact_id) or {}
    label = ESCALATION_LABELS.get(reason, "Needs a person")
    if conversation_id:
        repo.update(CONVERSATIONS, conversation_id, status="needs_human", escalated_at=clock.iso(clock.now_utc()),
                    escalation_reason=reason, summary=summary or None)
    activity.log(repo, kind="escalated", contact_id=contact_id, actor="ai", summary=f"{label}: {summary}"[:500],
                 ref_type="conversation" if conversation_id else ("call" if call_id else None),
                 ref_id=conversation_id or call_id, payload={"reason": reason})
    activity.notify(repo, kind="escalated", title=f"{contact.get('name') or 'A customer'}: {label.lower()}",
                    body=summary, contact_id=contact_id,
                    ref_type="conversation" if conversation_id else ("call" if call_id else "contact"),
                    ref_id=conversation_id or call_id or contact_id)


def _is_open_now(ctx: AssistantContext) -> bool:
    tz = scheduling.tz_of(ctx.repo)
    local = clock.now_utc().astimezone(tz)
    for o, c in ctx.conf["hours"].get(scheduling.DAY_KEYS[local.weekday()], []):
        if datetime.combine(local.date(), time.fromisoformat(o), tz) <= local < datetime.combine(local.date(), time.fromisoformat(c), tz):
            return True
    return False


_HANDLERS = {
    "check_availability": _check_availability,
    "book_appointment": _book,
    "save_contact_details": _save_details,
    "register_interest": _register_interest,
    "escalate_to_human": _escalate,
    "take_message": _take_message,
}
