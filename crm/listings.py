"""The agency's listing book — dummy data standing in for a live listings feed.

Single source of truth for listings: `agent/context_pack.py` builds the system prompt
from this, and the Listings tab in the UI reads the same rows. Six listings is small
enough that the whole book fits in the system prompt, so there is no retrieval/RAG step
in this build — the AI is simply told everything and answers from it.

Keep it at roughly this size. Once the book outgrows a prompt, this is the module that
grows a lookup tool instead, and nothing else needs to change.
"""

from __future__ import annotations

# status drives what the AI is allowed to offer:
#   available   -> can discuss and invite to an inspection
#   under_offer -> can discuss, but must say it's under offer
#   sold/leased -> historical; mention only if asked directly
LISTINGS: list[dict] = [
    {
        "id": "cameron-st",
        "type": "for_sale",
        "status": "available",
        "address": "14 Cameron Street, Balmain",
        "suburb": "Balmain",
        "beds": 3,
        "baths": 2,
        "parking": 0,
        "summary": "Freestanding Victorian terrace, renovated kitchen, private courtyard",
        "price_guide": "$2.1m - $2.3m",
        "open_home": "Saturday 10:00am - 10:30am",
        "agent_id": "wren",
    },
    {
        "id": "nicholson-st",
        "type": "for_rent",
        "status": "available",
        "address": "8/22 Nicholson Street, Balmain",
        "suburb": "Balmain",
        "beds": 2,
        "baths": 1,
        "parking": 1,
        "summary": "Top-floor apartment, north-facing balcony, secure off-street parking",
        "weekly_rent": "$780/week",
        "available_from": "now",
        "open_home": "Wednesday 5:30pm - 5:45pm",
        "agent_id": "obrien",
    },
    {
        "id": "beattie-st",
        "type": "for_sale",
        "status": "available",
        "address": "61 Beattie Street, Balmain",
        "suburb": "Balmain",
        "beds": 4,
        "baths": 2,
        "parking": 1,
        "summary": "Double-fronted family home, district views from the upper level, lock-up garage",
        "price_guide": "$3.4m - $3.6m",
        "open_home": "Saturday 11:00am - 11:30am",
        "agent_id": "wren",
    },
    {
        "id": "evans-st",
        "type": "for_sale",
        "status": "under_offer",
        "address": "3/109 Evans Street, Rozelle",
        "suburb": "Rozelle",
        "beds": 2,
        "baths": 1,
        "parking": 1,
        "summary": "Ground-floor garden apartment in a boutique block of six",
        "price_guide": "$1.25m - $1.35m",
        "open_home": "By appointment",
        "agent_id": "nguyen",
    },
    {
        "id": "darling-st",
        "type": "for_rent",
        "status": "available",
        "address": "412/180 Darling Street, Balmain",
        "suburb": "Balmain",
        "beds": 1,
        "baths": 1,
        "parking": 0,
        "summary": "Studio-style apartment above the shops, walk to ferry, ideal for a single professional",
        "weekly_rent": "$540/week",
        "available_from": "12 October",
        "open_home": "Wednesday 6:00pm - 6:15pm",
        "agent_id": "obrien",
    },
    {
        "id": "wharf-rd",
        "type": "for_sale",
        "status": "available",
        "address": "27 Wharf Road, Birchgrove",
        "suburb": "Birchgrove",
        "beds": 5,
        "baths": 3,
        "parking": 2,
        "summary": "Waterfront home with harbour frontage, pool, and private jetty",
        "price_guide": "$8.5m - $9.2m",
        "open_home": "Saturday 12:00pm - 12:30pm",
        "agent_id": "wren",
    },
]

# id -> listing, for the O(1) lookups the store and the API do constantly.
BY_ID: dict[str, dict] = {listing["id"]: listing for listing in LISTINGS}


def get(listing_id: str) -> dict | None:
    return BY_ID.get(listing_id)


def all_listings() -> list[dict]:
    return list(LISTINGS)


def _price_line(listing: dict) -> str:
    if listing["type"] == "for_sale":
        return f"price guide {listing['price_guide']}"
    return f"{listing['weekly_rent']}, available {listing['available_from']}"


def prompt_block() -> str:
    """The listing book as the system prompt sees it.

    Includes the listing id on each line so the report model can name exactly which
    listings came up in a call without having to match on address strings.
    """
    lines = []
    for listing in LISTINGS:
        label = "FOR SALE" if listing["type"] == "for_sale" else "FOR RENT"
        status = "" if listing["status"] == "available" else f" [{listing['status'].upper()}]"
        lines.append(
            f"- [{listing['id']}] {label}{status}: {listing['address']} — "
            f"{listing['beds']} bed, {listing['baths']} bath, {listing['parking']} car. "
            f"{listing['summary']}. {_price_line(listing)}. "
            f"Inspection: {listing['open_home']}."
        )
    return "\n".join(lines)
