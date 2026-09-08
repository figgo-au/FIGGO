"""Per-call memory of which properties have been put to the caller.

The transcript alone is not enough. Tool results live only inside the turn that fetched
them, so by the next turn the AI has only its own sentence to go on -- if it showed two
properties and described one, the other is gone. A caller saying "can you repeat those?"
or "tell me about the second one" would get a re-search at best, an invention at worst.

This is the working set for the call: what has been shown, what the caller liked, what
they ruled out. It is injected into context every turn, so the AI can always answer from
it without another search.

It is also the honest source for `listings_discussed` on the end-of-call report. That field
used to be the model's recollection of its own conversation; now it is a record of what was
actually fetched and shown.

State is per `call_id` and in-memory, matching `conversation.py`. It dies with the call,
which is correct -- the durable record is the CallReport.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from crm import listings

# How many properties to carry in context. A caller cannot hold more than a handful, and
# every entry costs tokens on every turn. Entries the caller reacted to are never dropped.
MAX_TRACKED = 8

SHOWN = "shown"
INTERESTED = "interested"
REJECTED = "rejected"


@dataclass
class Entry:
    listing_id: str
    status: str = SHOWN
    note: str | None = None      # why they rejected it, or what they liked
    at: str = ""

    def line(self) -> str:
        row = listings.get(self.listing_id)
        if row is None:
            return f"- [{self.listing_id}] (no longer in the book)"
        label = {SHOWN: "shown", INTERESTED: "INTERESTED", REJECTED: "ruled out"}[self.status]
        base = (
            f"- [{self.listing_id}] {row['address']} — {row['beds']} bed, "
            f"{listings.price_line(row)} — {label}"
        )
        return f"{base} ({self.note})" if self.note else base


_shortlists: dict[str, list[Entry]] = {}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def record_shown(call_id: str, listing_ids: list[str]) -> None:
    """Note properties that were just put to the caller. Re-showing does not duplicate."""
    entries = _shortlists.setdefault(call_id, [])
    known = {e.listing_id for e in entries}
    for listing_id in listing_ids:
        if listing_id not in known:
            entries.append(Entry(listing_id=listing_id, at=_now()))
            known.add(listing_id)
    _trim(entries)


def set_status(call_id: str, listing_id: str, status: str, note: str | None = None) -> bool:
    """Record a reaction. Returns False if the property was never actually shown."""
    entries = _shortlists.setdefault(call_id, [])
    for entry in entries:
        if entry.listing_id == listing_id:
            entry.status = status
            entry.note = note or entry.note
            return True
    # Reacting to something never shown means the model invented it -- refuse rather than
    # silently create a record of a conversation that didn't happen.
    return False


def _trim(entries: list[Entry]) -> None:
    """Drop the oldest merely-shown entries. Anything the caller reacted to survives."""
    while len(entries) > MAX_TRACKED:
        droppable = next((i for i, e in enumerate(entries) if e.status == SHOWN), None)
        if droppable is None:
            return
        entries.pop(droppable)


def get(call_id: str) -> list[Entry]:
    return list(_shortlists.get(call_id, []))


def discussed_ids(call_id: str) -> list[str]:
    """Every property actually put to this caller. Fact, not the model's recollection."""
    return [e.listing_id for e in _shortlists.get(call_id, [])]


def rejected_ids(call_id: str) -> list[str]:
    return [e.listing_id for e in _shortlists.get(call_id, []) if e.status == REJECTED]


def interested_ids(call_id: str) -> list[str]:
    return [e.listing_id for e in _shortlists.get(call_id, []) if e.status == INTERESTED]


def clear(call_id: str) -> None:
    _shortlists.pop(call_id, None)


def context_block(call_id: str) -> str:
    """What the AI sees each turn. Empty string when nothing has been shown yet."""
    entries = _shortlists.get(call_id, [])
    if not entries:
        return ""
    lines = "\n".join(e.line() for e in entries)
    return (
        "PROPERTIES ALREADY PUT TO THIS CALLER (in the order you raised them).\n"
        "You may answer questions about these directly -- repeat them, compare them, or "
        "refer to 'the second one' -- without searching again. Do not re-offer anything "
        "ruled out unless the caller reopens it.\n"
        f"{lines}"
    )
