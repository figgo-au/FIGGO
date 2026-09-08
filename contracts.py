# contracts.py — SHARED. Changes require a PR approved by both of us.
#
# Transcribed verbatim from EPIC.md §4.2. This file is the seam between Track A
# (voice/) and Track B (agent/): nothing here is invented, and nothing here
# changes without both of us on the PR.
#
# 2026-09-04 — extended beyond EPIC.md §4.2 for the end-to-end demo: `CallReport`
# gained `classification` and `listings_discussed`, and the CRM shapes (Listing,
# Contact, CallRecord) were added so calls can be filed against a listing. EPIC.md
# still describes the smaller version; it needs the same joint PR to catch up.
from typing import TypedDict


class Turn(TypedDict):
    role: str          # "caller" | "ai"
    text: str
    at: str             # UTC ISO-8601


# How warm the lead is, decided by the model at the end of the call. Drives the
# coloured badge in the Listings tab.
CLASSIFICATIONS = ["highly_probable", "needs_follow_up", "rejected", "unclassified"]

CLASSIFICATION_LABELS = {
    "highly_probable": "Highly probable",
    "needs_follow_up": "Needs follow-up",
    "rejected": "Rejected",
    "unclassified": "Unclassified",
}


class CallReport(TypedDict):
    caller_name: str | None
    caller_contact: str | None
    reason_for_call: str
    key_details: list[str]      # bullet points pulled from the conversation
    guardrail_flags: list[str]  # e.g. "asked for a diagnosis — deflected"
    recommended_next_action: str
    call_duration_turns: int
    classification: str         # one of CLASSIFICATIONS
    listings_discussed: list[str]   # listing ids from crm/listings.py


class Listing(TypedDict):
    id: str
    type: str            # "for_sale" | "for_rent"
    status: str          # "available" | "under_offer" | "sold" | "leased"
    address: str
    suburb: str
    beds: int
    baths: int
    parking: int
    summary: str
    agent_id: str


class Contact(TypedDict):
    id: str
    name: str | None
    phone: str | None        # E.164 where we have it
    email: str | None
    first_seen: str          # UTC ISO-8601 -- first time we heard from them
    last_seen: str           # UTC ISO-8601 -- most recent call
    agency_id: str | None    # reserved for multi-tenancy (Backend-12); None = single tenant


class CallRecord(TypedDict):
    id: str
    call_id: str
    contact_id: str | None
    listing_ids: list[str]
    direction: str       # "incoming" | "outgoing"
    at: str              # UTC ISO-8601
    classification: str  # one of CLASSIFICATIONS
    summary: str         # one-line reason_for_call, for the listing timeline
    report: CallReport | None    # full report; None for seeded historical calls
