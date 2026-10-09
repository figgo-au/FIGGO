"""The AI front desk: one engine for web chat, Instagram/Facebook/WhatsApp DMs and phone calls.

`respond` takes a conversation's transcript (the model's own record, append-only) and the
customer's new message, runs one turn with the front-desk tools, and returns the reply and
what happened (booked, escalated, details saved). Channels decide how the reply travels;
this file never sends anything itself.

It always takes the business explicitly (a repo bound to it): public pages, webhooks and
phone calls arrive with nobody signed in, so nothing here may ask "whose request is this?".
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from types import SimpleNamespace

import config
from assistant import prompts, spend
from assistant.tools import AssistantContext, dispatch, escalate, tools_for
from business.profile import DEMO_BUSINESS, get_profile
from core import claude, clock
from crm import knowledge, scheduling, settings
from crm.phone import display
from crm.repo import Repo
from crm.tables import BOOKINGS, CALLS, CONTACTS, CONVERSATIONS, MESSAGES, TEAM

log = logging.getLogger(__name__)

HOLDING_REPLY = ("Thanks for your message. I've passed it to the team and someone will get back to you "
                 "as soon as they can.")
VOICE_HOLDING_REPLY = ("Thanks for calling. I'm having trouble right now, so I've passed your details to the "
                       "team and someone will call you back.")


@dataclass
class Reply:
    text: str
    events: list[dict] = field(default_factory=list)
    cost_usd: float = 0.0
    fallback: bool = False          # the AI didn't run (limit, outage): a holding reply was used


# --- transcript storage --------------------------------------------------------------------

_SAFE = {
    "text": ("type", "text"),
    "tool_use": ("type", "id", "name", "input"),
    "tool_result": ("type", "tool_use_id", "content", "is_error"),
    "thinking": ("type", "thinking", "signature"),
    "redacted_thinking": ("type", "data"),
}


def _block(b):
    if isinstance(b, dict):
        return b
    if hasattr(b, "model_dump"):
        full = b.model_dump()
    elif isinstance(b, SimpleNamespace):       # the tests' fake client
        full = dict(vars(b))
    else:
        return b
    keep = _SAFE.get(full.get("type"))
    return {k: full[k] for k in keep if k in full} if keep else full


def serialize(messages: list) -> list:
    """The transcript as plain JSON, every block kept (thinking included) so the next turn
    replays exactly what the model produced -- never rebuilt or edited."""
    out = []
    for m in messages:
        content = m["content"]
        out.append({"role": m["role"], "content": [_block(b) for b in content] if isinstance(content, list) else content})
    return out


# --- per-turn context ------------------------------------------------------------------------

def _sent_since_last_reply(repo: Repo, conversation_id: str | None) -> list[str]:
    """Messages the customer got since the AI last spoke that the AI didn't write (a staff
    reply, a new-listing alert), so a reply like "yes please" makes sense to it."""
    if not conversation_id:
        return []
    out: list[str] = []
    seen_outbound = False
    for m in repo.list(MESSAGES, {"conversation_id": conversation_id}, order="-at", limit=15):
        if m["direction"] == "in":
            if seen_outbound:
                break
            continue                                  # the message being answered now
        if m["author"] == "ai" and not (m.get("meta") or {}).get("kind"):
            break                                     # the AI's own last reply: it knows the rest
        seen_outbound = True
        if m["author"] == "system":
            continue
        who = "the team" if m["author"] == "staff" else "an automatic alert"
        out.append(f"({who}) {m['body'][:600]}")
        if len(out) >= 3:
            break
    return list(reversed(out))


def samples_allowed(repo: Repo, conversation_id: str | None = None, call_id: str | None = None) -> bool:
    """Sample listings and answers are for trying things out: the open-mode demo, the inbox
    simulator and the browser test call. A real customer is never told about a sample
    property or a sample office address."""
    if repo.business_id == DEMO_BUSINESS["id"]:
        return True
    if conversation_id:
        conv = repo.get(CONVERSATIONS, conversation_id)
        return bool(conv and conv.get("is_test"))
    if call_id:
        call = repo.get(CALLS, call_id)
        return bool(call and call.get("is_test"))
    return False


def turn_context(repo: Repo, contact: dict, channel: str, conf: dict, conversation_id: str | None = None) -> str:
    """What changes message to message, kept out of the cached system prompt."""
    tz = scheduling.tz_of(repo)
    now = clock.now_utc().astimezone(tz)
    when = f"{now.strftime('%a')} {now.day} {now.strftime('%b %Y')}, {now.strftime('%I:%M%p').lstrip('0').lower()}"
    known = []
    if contact.get("name") and contact["name"] != "Unknown visitor":
        known.append(f"name {contact['name']}")
    known.append(f"phone {display(contact['phone_e164'])}" if contact.get("phone_e164") else "no phone yet")
    if contact.get("email"):
        known.append(f"email {contact['email']}")
    upcoming = repo.list(BOOKINGS, {"contact_id": contact["id"], "status": "confirmed",
                                    "ends_at__gt": clock.iso(clock.now_utc())}, order="starts_at", limit=3)
    kinds = {k["id"]: k["label"] for k in conf["booking"]["kinds"]}
    booked = "; ".join(f"{kinds.get(b['kind'], b['kind'])} {scheduling.label(clock.parse(b['starts_at']), tz)}" for b in upcoming)
    sent = _sent_since_last_reply(repo, conversation_id)
    sent_text = ("\nSent to them since your last reply (they may be answering this):\n" + "\n".join(sent)) if sent else ""
    return (f"<turn_context>\nNow: {when} ({tz}).\nChannel: {prompts.defaults_for_channel(channel)}.\n"
            f"On file for this customer: {'; '.join(known)}." + (f"\nAlready booked: {booked}." if booked else "")
            + sent_text + "\n</turn_context>")


_MD = re.compile(r"(\*\*|__|`|^#+\s*|^\s*[-*]\s+)", re.MULTILINE)
_URL = re.compile(r"https?://\S+")
_EMOJI = re.compile("[\U0001F300-\U0001FAFF☀-➿]")


def tidy(text: str, style: str) -> str:
    text = (text or "").strip()
    if style == "voice":
        text = _URL.sub("", _EMOJI.sub("", _MD.sub("", text)))
        text = re.sub(r"\s+", " ", text)
    else:
        text = text.replace("**", "")
    return text.strip()


# --- the turn ---------------------------------------------------------------------------------

def respond(repo: Repo, *, contact_id: str, channel: str, transcript: list, inbound: str,
            style: str = "chat", conversation_id: str | None = None, call_id: str | None = None) -> Reply:
    """Run one turn. `transcript` is extended in place (append-only); persist it after."""
    profile = get_profile(repo.business_id)
    conf = settings.get(repo)
    contact = repo.get(CONTACTS, contact_id)
    holding = VOICE_HOLDING_REPLY if style == "voice" else HOLDING_REPLY

    allowed, why = spend.allowed(repo)
    if not conf["assistant"].get("enabled", True) or not allowed:
        reason = "ai_limit" if not allowed else "other"
        escalate(repo, contact_id=contact_id, conversation_id=conversation_id, call_id=call_id, reason=reason,
                 summary=f"New message received while the AI was off ({why or 'switched off in settings'}): "
                         f"{inbound[:300]}", channel=channel)
        return Reply(holding, [{"type": "escalated", "reason": reason}], 0.0, True)

    team = repo.list(TEAM, {"active": True}, order="name", limit=50)
    samples = samples_allowed(repo, conversation_id, call_id)
    system = prompts.system_prompt(profile, conf, knowledge.as_text(repo, include_samples=samples), team, style)
    ctx = AssistantContext(repo=repo, contact_id=contact_id, channel=channel, style=style,
                           conversation_id=conversation_id, call_id=call_id, conf=conf, profile=profile,
                           include_samples=samples)
    transcript.append({"role": "user", "content": [
        {"type": "text", "text": turn_context(repo, contact, channel, conf, conversation_id)},
        {"type": "text", "text": f"<customer_message>\n{inbound.strip()[:2000]}\n</customer_message>"},
    ]})
    try:
        result = claude.run_turn(system=system, tools=tools_for(profile), messages=transcript,
                                 dispatch=lambda name, args: dispatch(ctx, name, args), max_rounds=6,
                                 model=config.ASSISTANT_MODEL, effort=config.ASSISTANT_EFFORT,
                                 max_tokens=config.ASSISTANT_MAX_TOKENS, log_tool_results=False)
    except Exception as exc:                       # an outage must never leave a customer unanswered
        log.warning("assistant turn failed: %s", type(exc).__name__)
        escalate(repo, contact_id=contact_id, conversation_id=conversation_id, call_id=call_id, reason="other",
                 summary=f"The AI couldn't answer ({type(exc).__name__}); the customer said: {inbound[:300]}",
                 channel=channel)
        return Reply(holding, ctx.events + [{"type": "escalated", "reason": "error"}], 0.0, True)

    cost = result.usage.cost_usd(config.ASSISTANT_MODEL)
    spend.record(repo, cost)
    text = tidy(result.text, style) or ("Thanks, I've passed that on to the team." if ctx.events else holding)
    return Reply(text, ctx.events, cost, False)
