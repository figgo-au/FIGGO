"""A phone call with the AI front desk, whichever way it arrives (the browser test call, or a
real number through Twilio).

    start  -> who's calling (contact by number), after hours or not, the greeting
    turn   -> what they said -> the same engine as chat, in voice style -> what to say back
    end    -> duration, the report and verdict (highly probable / follow-up / not a fit),
              the timeline, and the owner's bell if it matters

The AI says it's an AI in its first sentence (prompts.greeting, voice). Calls are not
recorded; the transcript is what was recognised and said.
"""

from __future__ import annotations

import logging
from datetime import datetime, time

from assistant import engine, prompts
from assistant import report as ai_report
from business.profile import get_profile
from core import clock
from crm import activity, contacts, scheduling, settings
from crm.phone import display, to_e164
from crm.repo import Repo
from crm.tables import BOOKINGS, CALLS, CONTACTS
from voice import languages

log = logging.getLogger(__name__)


def is_after_hours(repo: Repo, conf: dict | None = None, at: datetime | None = None) -> bool:
    """Outside the business's opening hours, now or at `at`."""
    conf = conf or settings.get(repo)
    tz = scheduling.tz_of(repo)
    local = (at or clock.now_utc()).astimezone(tz)
    for o, c in conf["hours"].get(scheduling.DAY_KEYS[local.weekday()], []):
        if datetime.combine(local.date(), time.fromisoformat(o), tz) <= local < datetime.combine(local.date(), time.fromisoformat(c), tz):
            return False
    return True


def greeting(repo: Repo, language: str) -> str:
    profile = get_profile(repo.business_id)
    conf = settings.get(repo)
    text = prompts.greeting(profile, conf, channel="voice")
    if language != languages.DEFAULT:
        text += " You can speak in your own language."
    return text


def start(repo: Repo, *, provider: str, from_number: str | None = None, to_number: str | None = None,
          external_id: str | None = None, language: str = languages.DEFAULT, is_test: bool = False,
          caller_name: str | None = None) -> dict:
    lang = languages.get(language)["code"]
    e164 = to_e164(from_number)
    if e164:
        contact, _ = contacts.find_or_create(repo, channel="voice", external_id=e164, phone=e164,
                                             source="voice_call", display_name=caller_name or display(e164),
                                             vertical=get_profile(repo.business_id).get("industry"))
    else:
        contact = contacts.create(repo, name=caller_name or "Test caller", source="voice_call", actor="staff",
                                  vertical=get_profile(repo.business_id).get("industry"))
    call = repo.insert(CALLS, {
        "contact_id": contact["id"], "provider": provider, "external_id": external_id, "from_e164": e164,
        "to_e164": to_e164(to_number), "language": lang, "after_hours": is_after_hours(repo), "is_test": is_test,
    })
    first = greeting(repo, lang)
    _append(repo, call["id"], "ai", first)
    return {**repo.get(CALLS, call["id"]), "greeting": first}


def _append(repo: Repo, call_id: str, who: str, text: str) -> dict:
    call = repo.get(CALLS, call_id)
    transcript = list(call.get("transcript") or []) + [{"who": who, "text": text, "at": clock.iso(clock.now_utc())}]
    return repo.update(CALLS, call_id, transcript=transcript)


def turn(repo: Repo, call_id: str, said: str) -> dict:
    """The caller said `said`; returns {"reply", "events"} and records both sides."""
    call = repo.get(CALLS, call_id)
    if call is None:
        raise KeyError(call_id)
    if call["status"] != "in_progress":
        raise ValueError("this call has ended")
    said = (said or "").strip()
    if not said:
        return {"reply": "Sorry, I didn't catch that. Could you say it again?", "events": []}
    _append(repo, call_id, "caller", said)
    state = list(call.get("ai_state") or [])
    reply = engine.respond(repo, contact_id=call["contact_id"], channel="voice", style="voice", transcript=state,
                           inbound=said, call_id=call_id)
    fields = {"ai_state": engine.serialize(state), "cost_usd": round(float(call.get("cost_usd") or 0) + reply.cost_usd, 4)}
    booked = next((e["booking_id"] for e in reply.events if e["type"] == "booked"), None)
    if booked:
        fields["booking_id"] = booked
    repo.update(CALLS, call_id, **fields)
    _append(repo, call_id, "ai", reply.text)
    contacts.advance(repo, call["contact_id"], "contacted", actor="ai")
    return {"reply": reply.text, "events": reply.events}


def end(repo: Repo, call_id: str, *, status: str = "completed", duration_s: int | None = None) -> dict:
    """Finish the call: duration, report, timeline, bell. Safe to call twice."""
    call = repo.get(CALLS, call_id)
    if call is None:
        raise KeyError(call_id)
    if call["status"] != "in_progress":
        return call
    ended = clock.now_utc()
    duration = duration_s if duration_s is not None else max(0, int((ended - clock.parse(call["started_at"])).total_seconds()))
    caller_spoke = any(t["who"] == "caller" for t in call.get("transcript") or [])
    final = status if status != "completed" or caller_spoke else "missed"
    repo.update(CALLS, call_id, status=final, ended_at=clock.iso(ended), duration_s=duration)
    rep = None
    if caller_spoke:
        msgs = [{"author": "customer" if t["who"] == "caller" else "ai", "body": t["text"]} for t in call["transcript"]]
        rep = ai_report.generate(repo, msgs, channel="voice")
        if rep:
            ai_report.apply(repo, rep, contact_id=call["contact_id"], call_id=call_id)
    contact = repo.get(CONTACTS, call["contact_id"]) or {}
    mins = f"{duration // 60} min {duration % 60}s" if duration >= 60 else f"{duration}s"
    verdict = f" · {contacts.classification_label(rep['classification'])}" if rep else ""
    when = "after hours" if call.get("after_hours") else "in business hours"
    activity.log(repo, kind="call", contact_id=call["contact_id"], actor="ai",
                 summary=(f"Call answered by the AI {when} · {mins}{verdict}" if final == "completed"
                          else f"Missed call {when}: the caller hung up before speaking"),
                 ref_type="call", ref_id=call_id, payload={"summary": (rep or {}).get("summary")}, is_sample=call.get("is_sample", False))
    if not call.get("is_test") and (final == "missed" or (rep and rep["classification"] == "highly_probable")):
        who = contact.get("name") or display(call.get("from_e164")) or "A caller"
        title = f"Missed call from {who}" if final == "missed" else f"{who} called and is keen"
        activity.notify(repo, kind="call", title=title, body=(rep or {}).get("summary") or "Call them back.",
                        ref_type="call", ref_id=call_id, contact_id=call["contact_id"])
    return repo.get(CALLS, call_id)


def summary_row(repo: Repo, call: dict) -> dict:
    contact = repo.get(CONTACTS, call["contact_id"]) if call.get("contact_id") else None
    booking = repo.get(BOOKINGS, call["booking_id"]) if call.get("booking_id") else None
    out = {k: v for k, v in call.items() if k != "ai_state"}
    out["contact"] = {"id": contact["id"], "name": contact.get("name"), "phone_display": display(contact.get("phone_e164")),
                      "stage": contact.get("stage")} if contact else None
    out["from_display"] = display(call.get("from_e164"))
    out["booking"] = {"id": booking["id"], "starts_at": booking["starts_at"], "kind": booking["kind"]} if booking else None
    return out
