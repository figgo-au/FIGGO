"""Sample data, so a demo (or a brand-new account that asks for it) never opens on empty
screens.

Two uses:
- the open-mode demo agency (no database, no accounts) is seeded on startup, once;
- a real account can press "Load sample data" and later "Clear sample data". Every row
  written here carries is_sample=true, and clearing deletes exactly those rows.

Every name, number and email is invented; numbers use the ACMA-reserved drama ranges
(04xx 491 570 for mobiles, (02) 5550 xxxx) so nobody real is ever "contacted".
"""

from __future__ import annotations

from datetime import timedelta

from core import clock
from crm import activity, contacts, team
from crm.phone import to_e164
from crm.repo import Repo
from crm.tables import ACTIVITIES, CONTACTS, HANDLES, NOTIFICATIONS, TEAM

# Mobile numbers 0491 570 006 - 0491 570 159 and 0491 571 xxx are reserved for fiction.
_PEOPLE_REAL_ESTATE = [
    # name, phone, email, source, stage, classification, days_ago, interest, notes
    ("Priya Raman", "0491 570 006", "priya.raman@example.com", "instagram_dm", "booked", "highly_probable", 1,
     {"listing_type": "for_sale", "suburbs": ["Balmain", "Rozelle"], "beds_min": 3, "budget_max": 2300000},
     "Relocating from Melbourne in January. Pre-approved."),
    ("Tom Fitzgerald", "0491 570 110", None, "voice_call", "qualified", "highly_probable", 2,
     {"listing_type": "for_sale", "suburbs": ["Birchgrove"], "beds_min": 2}, "Called after hours about 14 Cameron St."),
    ("Mei Lin Zhou", None, "meilin.z@example.com", "reel_popup", "contacted", "needs_follow_up", 3,
     {"listing_type": "for_rent", "suburbs": ["Leichhardt", "Annandale"], "beds_min": 2, "rent_max_pw": 950}, None),
    ("Arjun Mehta", "0491 570 157", "arjun.mehta@example.com", "whatsapp", "qualified", "highly_probable", 4,
     {"listing_type": "for_sale", "suburbs": ["Rozelle"], "beds_min": 3, "budget_max": 1900000},
     "Prefers WhatsApp. Messages in Hindi and English."),
    ("Hannah Brooks", "0491 570 158", None, "web_chat", "new", "unclassified", 0, {}, None),
    ("Daniel Okafor", "0491 571 204", "d.okafor@example.com", "manual", "won", "highly_probable", 20,
     {"listing_type": "for_sale"}, "Sold 7 Grove St. Vendor referral from Maggie (rental to sales)."),
    ("Sofia Rossi", "0491 571 377", None, "instagram_dm", "contacted", "needs_follow_up", 5,
     {"listing_type": "for_rent", "suburbs": ["Balmain"], "beds_min": 1}, None),
    ("Liam Nguyen", None, "liam.nguyen@example.com", "link_hub", "new", "unclassified", 1, {}, None),
    ("Grace Whitfield", "0491 571 512", "grace.w@example.com", "voice_call", "lost", "rejected", 11,
     {}, "Was looking in the eastern suburbs, outside our area."),
    ("Kenji Watanabe", "0491 571 640", None, "facebook_dm", "qualified", "needs_follow_up", 6,
     {"listing_type": "for_sale", "suburbs": ["Lilyfield"], "beds_min": 4}, None),
    ("Amelia Clarke", "0491 571 733", "amelia.clarke@example.com", "flash_offer", "booked", "highly_probable", 2,
     {"service": "appraisal"}, "Wants a free appraisal before listing in spring."),
    ("Rahul Singh", "0491 571 845", None, "whatsapp", "contacted", "needs_follow_up", 8,
     {"listing_type": "for_rent", "suburbs": ["Rozelle", "Lilyfield"], "beds_min": 3}, "Wrote in Punjabi."),
]

_PEOPLE_GENERIC = [
    ("Priya Raman", "0491 570 006", "priya.raman@example.com", "instagram_dm", "booked", "highly_probable", 1, {"service": "first visit"}, None),
    ("Tom Fitzgerald", "0491 570 110", None, "voice_call", "qualified", "highly_probable", 2, {"service": "quote"}, "Called after hours."),
    ("Mei Lin Zhou", None, "meilin.z@example.com", "reel_popup", "contacted", "needs_follow_up", 3, {}, None),
    ("Arjun Mehta", "0491 570 157", "arjun.mehta@example.com", "whatsapp", "qualified", "highly_probable", 4, {}, "Prefers WhatsApp."),
    ("Hannah Brooks", "0491 570 158", None, "web_chat", "new", "unclassified", 0, {}, None),
    ("Daniel Okafor", "0491 571 204", "d.okafor@example.com", "manual", "won", "highly_probable", 20, {}, "Regular since last year."),
    ("Sofia Rossi", "0491 571 377", None, "instagram_dm", "contacted", "needs_follow_up", 5, {}, None),
    ("Grace Whitfield", "0491 571 512", "grace.w@example.com", "voice_call", "lost", "rejected", 11, {}, "Outside the service area."),
]

_STORY = {
    "instagram_dm": [("message_in", "customer", "Asked about availability via Instagram"),
                     ("message_out", "ai", "AI answered and asked for a good time to talk")],
    "whatsapp": [("message_in", "customer", "Messaged on WhatsApp"),
                 ("message_out", "ai", "AI replied in the same language and took details")],
    "facebook_dm": [("message_in", "customer", "Messaged the Facebook page")],
    "voice_call": [("call", "ai", "AI answered the call, took name and number")],
    "web_chat": [("message_in", "customer", "Started a chat on the booking page")],
    "reel_popup": [("lead_captured", "customer", "Left details on a reel enquiry form")],
    "link_hub": [("lead_captured", "customer", "Left details on the link-in-bio page")],
    "flash_offer": [("lead_captured", "customer", "Responded to the flash offer")],
    "manual": [("note", "staff", "Added by the team")],
}


def has_sample(repo: Repo) -> bool:
    return repo.count(CONTACTS, {"is_sample": True}) > 0


def load(repo: Repo, industry: str | None) -> dict:
    """Write the sample set for this business. Safe to call twice: does nothing the second time."""
    if has_sample(repo):
        return {"loaded": False}
    now = clock.now_utc()
    people = _PEOPLE_REAL_ESTATE if industry == "real_estate" else _PEOPLE_GENERIC
    from business.profile import get_profile
    members = [m for m in team.seed_from_profile(repo, get_profile(repo.business_id)) if m["active"]]
    if not members:
        members = [team.add(repo, name=n, role=r, is_sample=True) for n, r in
                   (("Alex Morgan", "owner"), ("Jordan Lee", "staff"))]
    made = []
    for i, (name, phone, email, source, stage, cls, days, interest, notes) in enumerate(people):
        at = _business_hours_at(repo, now, days_ago=days, index=i)
        consent = stage in ("booked", "won", "qualified")
        c = repo.insert(CONTACTS, {
            "name": name, "phone_e164": to_e164(phone), "email": email, "source": source,
            "vertical": industry, "notes": notes, "interest": interest, "is_sample": True,
            "marketing_consent": consent, "consent_source": "sample" if consent else None,
            "consent_at": clock.iso(at) if consent else None,
            "owner_member_id": members[i % len(members)]["id"] if stage != "new" else None,
            "value_estimate": (2400.0 if industry == "real_estate" else 1500.0) if stage in ("qualified", "booked") else None,
            "created_at": clock.iso(at), "last_activity_at": clock.iso(at),
        })
        activity.log(repo, kind="created", contact_id=c["id"], summary=f"{name} added from {contacts.source_label(source)}",
                     at=clock.iso(at), is_sample=True)
        # Back-date the story so the list reads like real weeks of activity.
        for kind, actor, summary in _STORY.get(source, []):
            at += timedelta(minutes=3)
            activity.log(repo, kind=kind, contact_id=c["id"], actor=actor, summary=summary,
                         at=clock.iso(at), is_sample=True)
        if stage != "new":
            at += timedelta(minutes=5)
            repo.update(CONTACTS, c["id"], stage=stage, classification=cls,
                        won_value=(18500.0 if industry == "real_estate" else 2200.0) if stage == "won" else None)
            activity.log(repo, kind="stage_changed", contact_id=c["id"], actor="ai" if stage != "won" else "staff",
                         summary=f"Stage: New → {contacts.STAGE_LABELS[stage]}",
                         payload={"from": "new", "to": stage}, at=clock.iso(at), is_sample=True)
        c = repo.update(CONTACTS, c["id"], last_activity_at=clock.iso(at))
        made.append(c)
    _sample_bookings(repo, made, industry)
    _sample_conversations(repo, made, industry)
    _sample_knowledge(repo, industry)
    if industry == "real_estate":
        _sample_calls(repo, made)
        from crm import seed_listings
        seed_listings.load(repo, members, made)
    hot = [c for c in made if c["source"] in ("voice_call", "instagram_dm")][:2]
    for c in hot:
        activity.notify(repo, kind="escalated", title=f"{c['name']} is ready to talk to someone",
                        body="The AI qualified this lead and handed over.", contact_id=c["id"],
                        ref_type="contact", ref_id=c["id"], is_sample=True)
    return {"loaded": True, "contacts": len(made)}


def clear(repo: Repo) -> dict:
    """Delete every sample row (and only those). Order matters for the foreign keys."""
    counts = {}
    from crm import tables as t
    for table in [getattr(t, name) for name in getattr(t, "SAMPLE_CLEAR_ORDER", ())]:
        counts[table.name] = repo.delete_where(table, {"is_sample": True})
    counts["notifications"] = repo.delete_where(NOTIFICATIONS, {"is_sample": True})
    counts["activities"] = repo.delete_where(ACTIVITIES, {"is_sample": True})
    sample_ids = [c["id"] for c in repo.list(CONTACTS, {"is_sample": True}, limit=10000)]
    if sample_ids:
        repo.delete_where(HANDLES, {"contact_id__in": sample_ids})
    counts["contacts"] = repo.delete_where(CONTACTS, {"is_sample": True})
    counts["team_members"] = repo.delete_where(TEAM, {"is_sample": True})
    return counts


def _sample_bookings(repo: Repo, made: list[dict], industry: str | None) -> None:
    """Upcoming bookings for the booked leads, a finished one for each won customer."""
    from datetime import datetime, time
    from crm import scheduling, settings as settings_mod
    from crm.tables import BOOKINGS
    conf = settings_mod.get(repo)
    kinds = conf["booking"]["kinds"]
    tz = scheduling.tz_of(repo)
    today = clock.now_utc().astimezone(tz).date()
    plan = []
    for i, c in enumerate(c for c in made if c["stage"] == "booked"):
        plan.append((c, kinds[0], today + timedelta(days=1 + i), time(10 + 2 * i, 0), "confirmed",
                     "ai_chat" if i % 2 == 0 else "ai_voice"))
    callback = next((k for k in kinds if k["id"] == "callback"), kinds[-1])
    for i, c in enumerate(c for c in made if c["stage"] == "qualified"):
        plan.append((c, callback, today + timedelta(days=i), time(14 + i, 30), "confirmed", "ai_voice" if i == 0 else "staff"))
    for c in (c for c in made if c["stage"] == "won"):
        plan.append((c, kinds[-1] if len(kinds) > 1 else kinds[0], today - timedelta(days=9), time(11, 0), "completed", "staff"))
    for c, kind, day, hh, status, via in plan:
        start = datetime.combine(day, hh, tz)
        while start.weekday() == 6:              # nobody is booked in on a Sunday
            start += timedelta(days=1)
        end = start + timedelta(minutes=int(kind["minutes"]))
        b = repo.insert(BOOKINGS, {
            "contact_id": c["id"], "member_id": c.get("owner_member_id"), "kind": kind["id"],
            "title": f"{kind['label']} with {c['name']}", "starts_at": clock.iso(start), "ends_at": clock.iso(end),
            "status": status, "created_via": via, "is_sample": True,
            "notes": "Wants to see the kitchen and the north-facing yard." if industry == "real_estate" and status == "confirmed" else None,
        })
        activity.log(repo, kind="booking_created", contact_id=c["id"], actor="ai" if via.startswith("ai") else "staff",
                     summary=f"{kind['label']} booked for {scheduling.label(start, tz)} {scheduling.VIA_LABEL[via]}",
                     ref_type="booking", ref_id=b["id"], is_sample=True,
                     at=c["last_activity_at"])


def _sample_conversations(repo: Repo, made: list[dict], industry: str | None) -> None:
    from crm import seed_content
    from crm.conversations import CHANNELS_WITH_WINDOW
    from crm.tables import CONVERSATIONS, MESSAGES
    by_name = {c["name"]: c for c in made}
    threads = seed_content.THREADS_REAL_ESTATE if industry == "real_estate" else seed_content.THREADS_GENERIC
    for name, channel, status, lines, summary, cls in threads:
        c = by_name.get(name)
        if c is None:
            continue
        start = clock.parse(c["created_at"])
        report = None
        if summary:
            report = {"summary": summary, "reason_for_contact": "enquiry", "intent": "enquiry", "key_details": [],
                      "classification": cls, "classification_reason": "",
                      "recommended_next_action": "Call them back today." if status == "needs_human" else "Wait for their reply.",
                      "language": "en"}
        conv = repo.insert(CONVERSATIONS, {
            "contact_id": c["id"], "channel": channel, "status": status, "summary": summary, "classification": cls,
            "external_id": f"sample-{c['id']}" if channel != "web_chat" else None, "is_sample": True,
            "escalated_at": clock.iso(start + timedelta(minutes=8)) if status == "needs_human" else None,
            "escalation_reason": "ready_to_proceed" if status == "needs_human" else None,
            "report": report, "created_at": clock.iso(start),
        })
        at = start
        for author, body in lines:
            at += timedelta(minutes=2)
            repo.insert(MESSAGES, {"conversation_id": conv["id"], "direction": "in" if author == "customer" else "out",
                                   "author": author, "body": body, "delivery": None if author == "customer" else "sent",
                                   "at": clock.iso(at), "is_sample": True})
        fields = {"last_inbound_at": clock.iso(at), "last_outbound_at": clock.iso(at)}
        if channel in CHANNELS_WITH_WINDOW:
            fields["window_expires_at"] = clock.iso(at + timedelta(hours=24))
        repo.update(CONVERSATIONS, conv["id"], **fields)


def _sample_knowledge(repo: Repo, industry: str | None) -> None:
    from crm import knowledge, seed_content
    rows = seed_content.KNOWLEDGE_REAL_ESTATE if industry == "real_estate" else seed_content.KNOWLEDGE_GENERIC
    for title, body in rows:
        knowledge.add(repo, title=title, body=body, source="sample", is_sample=True)


def _business_hours_at(repo: Repo, now, *, days_ago: int, index: int):
    """A plausible moment for sample activity: that day, during the working day, local time,
    and never in the future."""
    from datetime import datetime, time
    from crm.scheduling import tz_of
    tz = tz_of(repo)
    local_now = now.astimezone(tz)
    day = local_now.date() - timedelta(days=days_ago)
    minutes = 8 * 60 + 40 + (index * 47) % (8 * 60)          # between 8:40am and about 4:40pm
    at = datetime.combine(day, time(0), tz) + timedelta(minutes=minutes)
    if at > local_now:
        at = local_now - timedelta(minutes=20 + index * 7)
    return at.astimezone(now.tzinfo)


def _sample_calls(repo: Repo, made: list[dict]) -> None:
    from crm import seed_content
    from crm.tables import CALLS
    by_name = {c["name"]: c for c in made}
    for name, after_hours, minutes, lines, summary, cls in seed_content.CALLS:
        c = by_name.get(name)
        if c is None:
            continue
        start = clock.parse(c["created_at"])
        if after_hours:
            start = start.replace(hour=9, minute=40)            # 7:40pm in Sydney, in UTC terms
        at, transcript = start, []
        for who, text in lines:
            transcript.append({"who": who, "text": text, "at": clock.iso(at)})
            at += timedelta(seconds=20)
        repo.insert(CALLS, {
            "contact_id": c["id"], "provider": "twilio", "from_e164": c.get("phone_e164"), "status": "completed",
            "started_at": clock.iso(start), "ended_at": clock.iso(start + timedelta(minutes=minutes)),
            "duration_s": minutes * 60 + 12, "after_hours": after_hours, "language": "en-AU", "transcript": transcript,
            "summary": summary, "classification": cls, "is_sample": True,
            "report": {"summary": summary, "key_details": [], "classification": cls,
                       "recommended_next_action": "Confirm the inspection by text." if cls == "highly_probable" else "No follow-up needed.",
                       "intent": "buying", "reason_for_contact": "enquiry", "classification_reason": "", "language": "en"},
        })
