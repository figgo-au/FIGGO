"""The agency's listing book — dummy data standing in for a live listings feed.

Single source of truth for listings: the search tool (`crm/search.py`), the Listings tab,
and the report's id-matching all read from here.

Two kinds of price field on every row, and the distinction matters:

    price_guide / weekly_rent   display strings the AI reads aloud verbatim
    price_min / price_max / rent_pw   integers, the only thing filters ever touch

Never filter on the display strings. "$2.1m - $2.3m" is not a number, and the AI must
quote the guide exactly as written rather than a figure we derived.

`status` drives what the AI may offer:
    available    discuss freely, invite to an inspection
    under_offer  discuss, but must say it is under offer
    sold/leased  historical; mention only if asked about by name
"""

from __future__ import annotations

# --- For sale -----------------------------------------------------------------

_FOR_SALE = [
    {
        "id": "cameron-st", "status": "available",
        "address": "14 Cameron Street, Balmain", "suburb": "Balmain",
        "beds": 3, "baths": 2, "parking": 0,
        "summary": "Freestanding Victorian terrace, renovated kitchen, private courtyard",
        "price_guide": "$2.1m - $2.3m", "price_min": 2_100_000, "price_max": 2_300_000,
        "open_home": "Saturday 10:00am - 10:30am", "agent_id": "wren",
    },
    {
        "id": "beattie-st", "status": "available",
        "address": "61 Beattie Street, Balmain", "suburb": "Balmain",
        "beds": 4, "baths": 2, "parking": 1,
        "summary": "Double-fronted family home, district views from the upper level, lock-up garage",
        "price_guide": "$3.4m - $3.6m", "price_min": 3_400_000, "price_max": 3_600_000,
        "open_home": "Saturday 11:00am - 11:30am", "agent_id": "wren",
    },
    {
        "id": "mullens-st", "status": "available",
        "address": "88 Mullens Street, Balmain", "suburb": "Balmain",
        "beds": 2, "baths": 1, "parking": 0,
        "summary": "Original workers cottage, high ceilings, sunny north-facing rear garden",
        "price_guide": "$1.6m - $1.75m", "price_min": 1_600_000, "price_max": 1_750_000,
        "open_home": "Saturday 9:00am - 9:30am", "agent_id": "nguyen",
    },
    {
        "id": "darvall-st", "status": "available",
        "address": "12 Darvall Street, Balmain", "suburb": "Balmain",
        "beds": 3, "baths": 1, "parking": 1,
        "summary": "Brick semi, quiet cul-de-sac, level lawn and established gardens",
        "price_guide": "$2.4m - $2.6m", "price_min": 2_400_000, "price_max": 2_600_000,
        "open_home": "Saturday 12:00pm - 12:30pm", "agent_id": "wren",
    },
    {
        "id": "evans-st", "status": "under_offer",
        "address": "3/109 Evans Street, Rozelle", "suburb": "Rozelle",
        "beds": 2, "baths": 1, "parking": 1,
        "summary": "Ground-floor garden apartment in a boutique block of six",
        "price_guide": "$1.25m - $1.35m", "price_min": 1_250_000, "price_max": 1_350_000,
        "open_home": "By appointment", "agent_id": "nguyen",
    },
    {
        "id": "wharf-rd", "status": "available",
        "address": "27 Wharf Road, Birchgrove", "suburb": "Birchgrove",
        "beds": 5, "baths": 3, "parking": 2,
        "summary": "Waterfront home with harbour frontage, swimming pool and private jetty",
        "price_guide": "$8.5m - $9.2m", "price_min": 8_500_000, "price_max": 9_200_000,
        "open_home": "Saturday 12:00pm - 12:30pm", "agent_id": "wren",
    },
    {
        "id": "louisa-rd", "status": "available",
        "address": "104 Louisa Road, Birchgrove", "suburb": "Birchgrove",
        "beds": 4, "baths": 3, "parking": 1,
        "summary": "Architect-designed home on the peninsula, water glimpses from two levels",
        "price_guide": "$5.2m - $5.6m", "price_min": 5_200_000, "price_max": 5_600_000,
        "open_home": "Saturday 1:00pm - 1:30pm", "agent_id": "wren",
    },
    {
        "id": "hearn-st", "status": "available",
        "address": "5 Hearn Street, Leichhardt", "suburb": "Leichhardt",
        "beds": 3, "baths": 2, "parking": 2,
        "summary": "Freestanding home, open-plan living, double carport and low-maintenance yard",
        "price_guide": "$1.85m - $2.0m", "price_min": 1_850_000, "price_max": 2_000_000,
        "open_home": "Saturday 10:00am - 10:30am", "agent_id": "nguyen",
    },
    {
        "id": "norton-st", "status": "available",
        "address": "402/180 Norton Street, Leichhardt", "suburb": "Leichhardt",
        "beds": 2, "baths": 2, "parking": 1,
        "summary": "Modern apartment above the shops, secure parking, walk to light rail",
        "price_guide": "$980k - $1.05m", "price_min": 980_000, "price_max": 1_050_000,
        "open_home": "Saturday 11:00am - 11:30am", "agent_id": "nguyen",
    },
    {
        "id": "justin-st", "status": "available",
        "address": "19 Justin Street, Lilyfield", "suburb": "Lilyfield",
        "beds": 4, "baths": 2, "parking": 1,
        "summary": "Fully renovated family home, north-facing garden, close to the bay run",
        "price_guide": "$2.75m - $2.95m", "price_min": 2_750_000, "price_max": 2_950_000,
        "open_home": "Saturday 9:30am - 10:00am", "agent_id": "wren",
    },
    {
        "id": "perry-st", "status": "available",
        "address": "7 Perry Street, Lilyfield", "suburb": "Lilyfield",
        "beds": 3, "baths": 1, "parking": 0,
        "summary": "Original condition, needs full renovation, wide frontage with rear lane access",
        "price_guide": "$1.7m - $1.85m", "price_min": 1_700_000, "price_max": 1_850_000,
        "open_home": "Saturday 2:00pm - 2:30pm", "agent_id": "nguyen",
    },
    {
        "id": "johnston-st", "status": "available",
        "address": "244 Johnston Street, Annandale", "suburb": "Annandale",
        "beds": 4, "baths": 3, "parking": 2,
        "summary": "Grand Victorian on a wide block, period detail throughout, pool and studio",
        "price_guide": "$3.1m - $3.3m", "price_min": 3_100_000, "price_max": 3_300_000,
        "open_home": "Saturday 11:30am - 12:00pm", "agent_id": "wren",
    },
    {
        "id": "booth-st", "status": "available",
        "address": "61 Booth Street, Annandale", "suburb": "Annandale",
        "beds": 2, "baths": 1, "parking": 0,
        "summary": "Single-fronted terrace, updated bathroom, courtyard garden, quiet end of the street",
        "price_guide": "$1.4m - $1.5m", "price_min": 1_400_000, "price_max": 1_500_000,
        "open_home": "Saturday 10:30am - 11:00am", "agent_id": "nguyen",
    },
    {
        "id": "formosa-st", "status": "available",
        "address": "9 Formosa Street, Drummoyne", "suburb": "Drummoyne",
        "beds": 4, "baths": 2, "parking": 2,
        "summary": "Full brick home with water views, large entertaining terrace, double garage",
        "price_guide": "$2.9m - $3.15m", "price_min": 2_900_000, "price_max": 3_150_000,
        "open_home": "Saturday 1:00pm - 1:30pm", "agent_id": "wren",
    },
    {
        "id": "thompson-st", "status": "sold",
        "address": "22 Thompson Street, Drummoyne", "suburb": "Drummoyne",
        "beds": 3, "baths": 2, "parking": 1,
        "summary": "Renovated semi close to the ferry, sold prior to auction",
        "price_guide": "$1.95m - $2.1m", "price_min": 1_950_000, "price_max": 2_100_000,
        "open_home": "Not applicable", "agent_id": "nguyen",
    },
]

# --- For rent -----------------------------------------------------------------

_FOR_RENT = [
    {
        "id": "nicholson-st", "status": "available",
        "address": "8/22 Nicholson Street, Balmain", "suburb": "Balmain",
        "beds": 2, "baths": 1, "parking": 1,
        "summary": "Top-floor apartment, north-facing balcony, secure off-street parking",
        "weekly_rent": "$780/week", "rent_pw": 780, "available_from": "now",
        "open_home": "Wednesday 5:30pm - 5:45pm", "agent_id": "obrien",
    },
    {
        "id": "darling-st", "status": "available",
        "address": "412/180 Darling Street, Balmain", "suburb": "Balmain",
        "beds": 1, "baths": 1, "parking": 0,
        "summary": "Studio-style apartment above the shops, walk to the ferry, ideal for one professional",
        "weekly_rent": "$540/week", "rent_pw": 540, "available_from": "12 October",
        "open_home": "Wednesday 6:00pm - 6:15pm", "agent_id": "obrien",
    },
    {
        "id": "rowntree-st", "status": "available",
        "address": "15 Rowntree Street, Birchgrove", "suburb": "Birchgrove",
        "beds": 3, "baths": 2, "parking": 1,
        "summary": "Freestanding cottage with a large garden, pets considered on application",
        "weekly_rent": "$1,250/week", "rent_pw": 1250, "available_from": "1 October",
        "open_home": "Thursday 5:00pm - 5:20pm", "agent_id": "obrien",
    },
    {
        "id": "terry-st", "status": "available",
        "address": "6/40 Terry Street, Rozelle", "suburb": "Rozelle",
        "beds": 2, "baths": 1, "parking": 0,
        "summary": "Renovated unit in a small block, internal laundry, close to Darling Street",
        "weekly_rent": "$695/week", "rent_pw": 695, "available_from": "now",
        "open_home": "Wednesday 5:00pm - 5:15pm", "agent_id": "obrien",
    },
    {
        "id": "victoria-rd", "status": "available",
        "address": "88/500 Victoria Road, Rozelle", "suburb": "Rozelle",
        "beds": 1, "baths": 1, "parking": 1,
        "summary": "Modern one-bedder with secure parking and lift access",
        "weekly_rent": "$610/week", "rent_pw": 610, "available_from": "20 September",
        "open_home": "Wednesday 5:45pm - 6:00pm", "agent_id": "obrien",
    },
    {
        "id": "marion-st", "status": "available",
        "address": "31 Marion Street, Leichhardt", "suburb": "Leichhardt",
        "beds": 3, "baths": 1, "parking": 1,
        "summary": "Semi with a sunny backyard, walk to Norton Street cafes and schools",
        "weekly_rent": "$950/week", "rent_pw": 950, "available_from": "now",
        "open_home": "Thursday 5:30pm - 5:50pm", "agent_id": "obrien",
    },
    {
        "id": "allen-st", "status": "leased",
        "address": "12/7 Allen Street, Leichhardt", "suburb": "Leichhardt",
        "beds": 2, "baths": 2, "parking": 1,
        "summary": "Two-bedroom apartment with study nook, leased last week",
        "weekly_rent": "$820/week", "rent_pw": 820, "available_from": "Not available",
        "open_home": "Not applicable", "agent_id": "obrien",
    },
    {
        "id": "denison-st", "status": "available",
        "address": "45 Denison Street, Annandale", "suburb": "Annandale",
        "beds": 4, "baths": 2, "parking": 1,
        "summary": "Large family home, separate living areas, close to Annandale North Public",
        "weekly_rent": "$1,450/week", "rent_pw": 1450, "available_from": "5 October",
        "open_home": "Thursday 4:30pm - 4:50pm", "agent_id": "obrien",
    },
    {
        "id": "trafalgar-st", "status": "available",
        "address": "3/88 Trafalgar Street, Annandale", "suburb": "Annandale",
        "beds": 2, "baths": 1, "parking": 1,
        "summary": "Quiet rear-facing apartment, updated kitchen, small pet considered",
        "weekly_rent": "$740/week", "rent_pw": 740, "available_from": "now",
        "open_home": "Wednesday 4:45pm - 5:00pm", "agent_id": "obrien",
    },
    {
        "id": "tranmere-st", "status": "available",
        "address": "20 Tranmere Street, Drummoyne", "suburb": "Drummoyne",
        "beds": 3, "baths": 2, "parking": 2,
        "summary": "Modern townhouse with double garage, walk to the bay run and ferry",
        "weekly_rent": "$1,100/week", "rent_pw": 1100, "available_from": "28 September",
        "open_home": "Thursday 5:15pm - 5:35pm", "agent_id": "obrien",
    },
    {
        "id": "lyons-rd", "status": "available",
        "address": "9/155 Lyons Road, Drummoyne", "suburb": "Drummoyne",
        "beds": 2, "baths": 1, "parking": 1,
        "summary": "Bright apartment with balcony, security building, close to buses",
        "weekly_rent": "$700/week", "rent_pw": 700, "available_from": "now",
        "open_home": "Wednesday 6:15pm - 6:30pm", "agent_id": "obrien",
    },
]

LISTINGS: list[dict] = (
    [{**row, "type": "for_sale"} for row in _FOR_SALE]
    + [{**row, "type": "for_rent"} for row in _FOR_RENT]
)

BY_ID: dict[str, dict] = {row["id"]: row for row in LISTINGS}

SUBURBS: list[str] = sorted({row["suburb"] for row in LISTINGS})

# Statuses the AI may offer without qualification.
ACTIVE_STATUSES = {"available", "under_offer"}
# Statuses it may only discuss if the caller names the property.
INACTIVE_STATUSES = {"sold", "leased"}


def get(listing_id: str) -> dict | None:
    return BY_ID.get(listing_id)


def all_listings() -> list[dict]:
    return list(LISTINGS)


def price_line(listing: dict) -> str:
    """The price exactly as the AI should say it. Never derive a figure from the numerics."""
    if listing["type"] == "for_sale":
        return f"price guide {listing['price_guide']}"
    return f"{listing['weekly_rent']}, available {listing['available_from']}"


def display_line(listing: dict) -> str:
    """One listing as the search tool hands it back to the model."""
    label = "FOR SALE" if listing["type"] == "for_sale" else "FOR RENT"
    status = "" if listing["status"] == "available" else f" [{listing['status'].upper()}]"
    return (
        f"[{listing['id']}] {label}{status}: {listing['address']} — "
        f"{listing['beds']} bed, {listing['baths']} bath, {listing['parking']} car. "
        f"{listing['summary']}. {price_line(listing)}. "
        f"Inspection: {listing['open_home']}."
    )


def embedding_text(listing: dict) -> str:
    """The text indexed for semantic ranking.

    Deliberately richer than `display_line`: the KAN-16 finding was that one-line
    documents separate weakly, so property type, suburb context and bedroom count are
    spelled out in words the way a caller would say them ("three bedroom", "family home"),
    not just as digits a sentence embedder largely ignores.
    """
    kind = "for sale" if listing["type"] == "for_sale" else "for rent"
    size = f"{listing['beds']} bedroom" if listing["beds"] else "studio"
    parking = "with parking" if listing["parking"] else "no parking"
    scale = "family home" if listing["beds"] >= 4 else (
        "couple or small family" if listing["beds"] >= 2 else "single professional"
    )
    return (
        f"{listing['address']} in {listing['suburb']}, inner west Sydney. "
        f"{size}, {listing['baths']} bathroom, {parking}. "
        f"{listing['summary']}. "
        f"A property {kind}, suited to a {scale}. {price_line(listing)}."
    )


def id_address_block() -> str:
    """Compact id-to-address map for the report prompt, which only needs to match ids."""
    return "\n".join(f"- {row['id']}: {row['address']}" for row in LISTINGS)
