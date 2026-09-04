"""In-memory CRM: contacts and the calls filed against each listing.

Same posture as `agent/conversation.py` — a process-local dict, no database. Restarting
the server resets to the seeded history below, which is deliberate: it makes the demo
repeatable, and reset-between-pitches is a feature rather than a limitation at this stage.

A real call gets filed here by `demo.py` when `/api/call/end` runs. The seeded rows are
plausible history so a listing opened in the UI has a timeline from the first click,
instead of looking broken until someone has made six test calls.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from contracts import CallRecord, Contact

# --- State -------------------------------------------------------------------

_contacts: dict[str, Contact] = {}
_calls: dict[str, CallRecord] = {}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _ago(**kwargs) -> str:
    return (datetime.now(timezone.utc) - timedelta(**kwargs)).isoformat()


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:8]}"


# --- Contacts ----------------------------------------------------------------


def upsert_contact(name: str | None, phone: str | None) -> Contact | None:
    """File the caller.

    The AI asks for a name during the call, but callers don't always give one, so a
    contact is created from whatever is known. Matching is on phone first (the stable
    identifier), then on an exact name match — enough for a demo, and the place a real
    build would put proper identity resolution.

    Returns None when the call yielded neither a name nor a number: an anonymous caller
    who never identified themselves isn't a contact record, it's just a call.
    """
    if not name and not phone:
        return None

    existing = None
    if phone:
        existing = next((c for c in _contacts.values() if c["phone"] == phone), None)
    if existing is None and name:
        existing = next(
            (c for c in _contacts.values() if c["name"] and c["name"].lower() == name.lower()),
            None,
        )

    if existing:
        # Late-arriving detail fills a gap, but never overwrites something we already have.
        if name and not existing["name"]:
            existing["name"] = name
        if phone and not existing["phone"]:
            existing["phone"] = phone
        return existing

    contact = Contact(id=_new_id("ct"), name=name, phone=phone, created_at=_now())
    _contacts[contact["id"]] = contact
    return contact


def all_contacts() -> list[Contact]:
    return sorted(_contacts.values(), key=lambda c: c["created_at"], reverse=True)


def get_contact(contact_id: str) -> Contact | None:
    return _contacts.get(contact_id)


# --- Calls -------------------------------------------------------------------


def record_call(
    *,
    call_id: str,
    contact_id: str | None,
    listing_ids: list[str],
    classification: str,
    summary: str,
    report: dict | None = None,
    direction: str = "incoming",
    at: str | None = None,
) -> CallRecord:
    record = CallRecord(
        id=_new_id("cl"),
        call_id=call_id,
        contact_id=contact_id,
        listing_ids=list(listing_ids),
        direction=direction,
        at=at or _now(),
        classification=classification,
        summary=summary,
        report=report,
    )
    _calls[record["id"]] = record
    return record


def all_calls() -> list[CallRecord]:
    return sorted(_calls.values(), key=lambda c: c["at"], reverse=True)


def calls_for_listing(listing_id: str) -> list[CallRecord]:
    return [c for c in all_calls() if listing_id in c["listing_ids"]]


def hydrate(record: CallRecord) -> dict:
    """A call record with its contact inlined, for the UI."""
    contact = get_contact(record["contact_id"]) if record["contact_id"] else None
    return {**record, "contact": contact}


# --- Seed --------------------------------------------------------------------


def reset(seed: bool = True) -> None:
    _contacts.clear()
    _calls.clear()
    if seed:
        _seed()


def _seed() -> None:
    """Plausible history so every listing has a timeline before the first live call."""
    people = [
        ("Priya Raman", "0412 884 201"),
        ("Tom Whitfield", "0438 119 070"),
        ("Angela Costa", "0401 552 318"),
        ("Dev Sharma", "0455 903 744"),
        (None, "0427 610 885"),          # rang, never gave a name
        ("Hannah Boyd", "0490 227 651"),
    ]
    contacts = [upsert_contact(name, phone) for name, phone in people]

    seeded = [
        # (contact index, listing ids, direction, classification, summary, hours ago)
        (0, ["cameron-st"], "incoming", "highly_probable",
         "Asked about the Saturday open home, pre-approved and ready to buy", 5),
        (0, ["cameron-st"], "outgoing", "highly_probable",
         "Called back to confirm inspection time", 3),
        (1, ["cameron-st"], "incoming", "needs_follow_up",
         "Interested but wants to see the strata report first", 27),
        (2, ["beattie-st"], "incoming", "rejected",
         "Budget capped at $2.8m, well under the guide", 30),
        (3, ["beattie-st"], "incoming", "highly_probable",
         "Selling in Rozelle, wants an appraisal and to inspect", 52),
        (4, ["nicholson-st"], "incoming", "needs_follow_up",
         "Rental enquiry, asked about pets — needs owner's answer", 8),
        (5, ["nicholson-st", "darling-st"], "incoming", "needs_follow_up",
         "Comparing both rentals, wants to inspect on the same evening", 20),
        (1, ["darling-st"], "outgoing", "rejected",
         "Followed up on the studio — has since signed elsewhere", 74),
        (2, ["wharf-rd"], "incoming", "needs_follow_up",
         "Asked for the waterfront home's full contract of sale", 45),
        (3, ["evans-st"], "incoming", "rejected",
         "Wanted to inspect but it's already under offer", 60),
    ]

    for idx, listing_ids, direction, classification, summary, hours in seeded:
        contact = contacts[idx]
        record_call(
            call_id=f"seed_{uuid.uuid4().hex[:6]}",
            contact_id=contact["id"] if contact else None,
            listing_ids=listing_ids,
            classification=classification,
            summary=summary,
            direction=direction,
            at=_ago(hours=hours),
        )


reset()
