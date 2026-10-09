"""Real-estate tools for the front desk: searching and describing the agency's listings.

Only real-estate businesses get these (assistant/tools.tools_for). Both read the listing
book through crm/listings.py, which decides what may be said: filters are exact, the
customer's words only reorder, and a price is only ever the text the agency published.
Neither takes a business id; the repo in the context is already bound to this business.
"""

from __future__ import annotations

from core.claude import ToolReply
from crm import listings

SEARCH_LISTINGS = {
    "name": "search_listings",
    "description": ("Find the agency's current listings that fit what the customer wants. The filters are "
                    "exact; 'query' is their own words about the place (e.g. 'quiet street, north-facing "
                    "garden') and only changes the order. Returns up to 5, each with an id. Mention two or "
                    "three at most, briefly, and quote prices exactly as given. Only describe listings this "
                    "tool or lookup_listing returned."),
    "input_schema": {
        "type": "object",
        "properties": {
            "listing_type": {"type": "string", "enum": ["for_sale", "for_rent"],
                             "description": "Buying or renting."},
            "suburbs": {"type": "array", "items": {"type": "string"}, "description": "Suburb names they mentioned."},
            "min_beds": {"type": "integer"},
            "max_beds": {"type": "integer"},
            "min_price": {"type": "integer", "description": "Whole dollars to buy, or dollars per week to rent."},
            "max_price": {"type": "integer", "description": "Whole dollars to buy, or dollars per week to rent. Only if they said a budget."},
            "min_parking": {"type": "integer"},
            "query": {"type": "string", "description": "What they said they want, in their words."},
        },
        "required": ["listing_type"],
        "additionalProperties": False,
    },
}

LOOKUP_LISTING = {
    "name": "lookup_listing",
    "description": ("Everything you may say about one listing, by the id from search_listings or the address "
                    "the customer mentioned (e.g. '14 Cameron Street'). Use it before answering detailed "
                    "questions about a property, including one that has sold or been leased."),
    "input_schema": {
        "type": "object",
        "properties": {"listing": {"type": "string", "description": "Listing id or address."}},
        "required": ["listing"],
        "additionalProperties": False,
    },
}

TOOLS: list[dict] = [SEARCH_LISTINGS, LOOKUP_LISTING]


def _int(a: dict, key: str) -> int | None:
    value = a.get(key)
    if value in (None, ""):
        return None
    try:
        return max(0, int(value))
    except (TypeError, ValueError):
        raise ValueError(f"{key} must be a whole number") from None


def _search(ctx, a: dict) -> ToolReply:
    kind = a.get("listing_type")
    if kind not in listings.TYPES:
        return ToolReply("listing_type must be for_sale or for_rent. Ask whether they're buying or renting.", True)
    suburbs = [s for s in (a.get("suburbs") or []) if isinstance(s, str) and s.strip()][:10]
    f = listings.Filters(listing_type=kind, suburbs=suburbs, min_beds=_int(a, "min_beds"),
                         max_beds=_int(a, "max_beds"), min_price=_int(a, "min_price"),
                         max_price=_int(a, "max_price"), min_parking=_int(a, "min_parking"))
    result = listings.search(ctx.repo, f, query=a.get("query"), include_samples=ctx.include_samples)
    agents = listings.agent_names(ctx.repo)
    ctx.events.append({"type": "listings_shown", "ids": [r["id"] for r in result.rows]})
    extra = ""
    if result.unpriced:
        extra = (f"\n{result.unpriced} other listing(s) fit everything except the budget check, because the "
                 "agency hasn't published a price for them. You may say there are others without a published "
                 "price and offer to have an agent get in touch; never guess their price.")
    if not result.rows:
        where = f" in {', '.join(suburbs)}" if suburbs else ""
        return ToolReply(f"No current {listings.TYPES[kind].lower()} listings match{where}. Offer to note what "
                         "they're after (register_interest, with their OK to be told about new listings) so the "
                         "team lets them know when one comes up, or suggest widening the search." + extra)
    lines = "\n".join(listings.display_line(r, agents) for r in result.rows)
    more = f" (showing {len(result.rows)} of {result.total})" if result.total > len(result.rows) else ""
    return ToolReply(f"{result.total} matching listing(s){more}:\n{lines}{extra}")


def _lookup(ctx, a: dict) -> ToolReply:
    row = listings.find(ctx.repo, a.get("listing") or "", include_samples=ctx.include_samples)
    if row is None:
        return ToolReply("No listing matches that. Ask which property they mean, or search instead. "
                         "Don't describe a property the tools haven't returned.", True)
    ctx.events.append({"type": "listings_shown", "ids": [row["id"]]})
    return ToolReply(listings.detail_text(row, listings.agent_names(ctx.repo)))


HANDLERS: dict = {"search_listings": _search, "lookup_listing": _lookup}


def booking_listing(ctx, listing_ref: str | None) -> tuple[dict | None, str | None]:
    """The listing an inspection is for, checked against this business's book.
    Returns (listing, error message)."""
    if not listing_ref:
        return None, None
    row = listings.find(ctx.repo, listing_ref, include_samples=ctx.include_samples)
    if row is None:
        return None, "Unknown listing. Use the id from search_listings, or leave listing out."
    if row["status"] not in listings.OFFERABLE:
        return None, "That property is no longer available to inspect. Tell them, and offer similar listings."
    return row, None
