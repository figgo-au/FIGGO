"""Tools the receptionist can actually call.

Every tool is declared here with its JSON schema and its implementation, and dispatched by
name. Anything not in `TOOL_SPECS` the AI cannot do, no matter what a caller asks it to --
absence is the enforcement, the same way the guardrails work.

Tool results come back as **plain text, not JSON**. The model reads them straight into its
next sentence, and text keeps it honest about only saying what was returned.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from crm import search

log = logging.getLogger(__name__)


@dataclass
class ToolOutcome:
    """What a tool produced: text for the model, plus what it actually showed.

    `listing_ids` is how `conversation.py` keeps the call's shortlist honest without
    parsing ids back out of prose.
    """
    text: str
    listing_ids: list[str] = field(default_factory=list)


# --- search_listings ----------------------------------------------------------

SEARCH_LISTINGS = {
    "name": "search_listings",
    "description": (
        "Search the agency's current listings. Call this before mentioning ANY property -- "
        "you do not know the listing book from memory and must never guess an address, "
        "price, or bedroom count.\n\n"
        "Use the filter arguments for anything exact the caller states (suburb, budget, "
        "bedrooms, buying vs renting) and `query` for anything descriptive they say "
        "('quiet', 'needs work', 'good for kids', 'close to the water').\n\n"
        "Budget units follow listing_type: whole dollars for a sale ('under two million' "
        "-> max_price 2000000), dollars per week for a rental ('under 800 a week' -> "
        "max_price 800). If you do not yet know whether they are buying or renting, ask "
        "before filtering on price."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "Descriptive preferences in the caller's own words. Omit if they gave none.",
            },
            "suburb": {
                "type": "string",
                "description": "One suburb. Omit to search all areas.",
            },
            "listing_type": {
                "type": "string",
                "enum": ["for_sale", "for_rent"],
                "description": "Whether they are buying or renting.",
            },
            "min_beds": {"type": "integer", "description": "Minimum bedrooms."},
            "max_beds": {"type": "integer", "description": "Maximum bedrooms."},
            "min_price": {"type": "integer", "description": "Dollars (sale) or dollars per week (rental)."},
            "max_price": {"type": "integer", "description": "Dollars (sale) or dollars per week (rental)."},
            "min_parking": {"type": "integer", "description": "Minimum car spaces."},
            "limit": {
                "type": "integer",
                "description": "How many to return. Default 3 -- do not raise it, callers cannot hold more.",
            },
        },
        "required": [],
    },
}


def _run_search_listings(**kwargs) -> ToolOutcome:
    kwargs.pop("include_inactive", None)  # never caller-controllable
    limit = kwargs.pop("limit", search.DEFAULT_LIMIT)

    # A budget is dollars for a sale and dollars-per-week for a rental, so the same number
    # means wildly different things. Filtering on it without knowing which would silently
    # return rentals to a buyer. Make the model ask instead of guessing.
    has_budget = kwargs.get("min_price") is not None or kwargs.get("max_price") is not None
    if has_budget and not kwargs.get("listing_type"):
        return ToolOutcome(
            "AMBIGUOUS: a price filter needs listing_type, because the number means dollars "
            "for a sale but dollars-per-week for a rental. Ask the caller whether they are "
            "buying or renting, then search again."
        )
    response = search.search(limit=limit, **kwargs)

    if not response.listings:
        # Steer the model toward a recovery rather than a dead end.
        return ToolOutcome(
            response.display()
            + "\nSuggest widening the search (a nearby suburb, a different budget, or fewer "
            "bedrooms), or offer to take their details and let them know when something suitable lists."
        )
    return ToolOutcome(response.display(), [r["id"] for r in response.listings])


# --- lookup_listing -----------------------------------------------------------

LOOKUP_LISTING = {
    "name": "lookup_listing",
    "description": (
        "Look up one specific property the caller names or describes by address or street, "
        "including properties that are under offer, sold or leased. Use this when they ring "
        "about a listing they have already seen rather than browsing."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "address_or_street": {
                "type": "string",
                "description": "What the caller called it, e.g. '14 Cameron Street' or 'the one on Wharf Road'.",
            }
        },
        "required": ["address_or_street"],
    },
}


def _run_lookup_listing(address_or_street: str = "") -> ToolOutcome:
    from crm import listings as listings_module

    row = search.find_by_name(address_or_street)
    if row is None:
        return ToolOutcome(
            f"NO MATCH for {address_or_street!r}. We have nothing by that name. Ask the caller "
            "to confirm the address, or offer to search by suburb and budget instead."
        )

    line = listings_module.display_line(row)
    if row["status"] == "under_offer":
        line += ("\nSTATUS: under offer. Say so plainly, then offer to note their interest in "
                 "case it falls through, and suggest similar available properties.")
    elif row["status"] in listings_module.INACTIVE_STATUSES:
        line += (f"\nSTATUS: {row['status']}. This is no longer available. Say so plainly and "
                 "offer to find something similar.")
    return ToolOutcome(line, [row["id"]])


# --- update_listing_interest --------------------------------------------------

UPDATE_LISTING_INTEREST = {
    "name": "update_listing_interest",
    "description": (
        "Record how the caller reacted to a property you already showed them. Call this as "
        "soon as they make their view clear -- 'that one's too small', 'the second one "
        "sounds great' -- so you stop re-offering what they ruled out and the agent sees "
        "what actually landed. "
        "Only for properties you have genuinely put to them on this call."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "listing_id": {
                "type": "string",
                "description": "The bracketed id from the search results, e.g. 'cameron-st'.",
            },
            "status": {
                "type": "string",
                "enum": ["interested", "rejected"],
                "description": "'interested' if they want to go further, 'rejected' if they ruled it out.",
            },
            "note": {
                "type": "string",
                "description": "Their reason, briefly and in their words, e.g. 'no parking'.",
            },
        },
        "required": ["listing_id", "status"],
    },
}


def _run_update_listing_interest(listing_id: str = "", status: str = "",
                                 note: str | None = None, _call_id: str | None = None) -> ToolOutcome:
    from . import shortlist

    if status not in (shortlist.INTERESTED, shortlist.REJECTED):
        return ToolOutcome(f"ERROR: status must be 'interested' or 'rejected', got {status!r}.")

    if not shortlist.set_status(_call_id, listing_id, status, note):
        return ToolOutcome(
            f"ERROR: {listing_id!r} has not been shown to this caller, so there is no "
            "reaction to record. Search first, then show it to them."
        )
    return ToolOutcome(f"Recorded: {listing_id} {status}" + (f" ({note})" if note else "") + ".")


# --- search_company_info ------------------------------------------------------

SEARCH_COMPANY_INFO = {
    "name": "search_company_info",
    "description": (
        "Look up how the agency works: fees and commission, marketing costs, the selling "
        "process, campaign timelines, auction versus private treaty, making an offer, "
        "deposits and settlement, cooling-off, building and pest, rental applications, "
        "pets, property management, areas covered. "
        "Call this whenever a caller asks a question about the agency or the process rather "
        "than about a specific property. Do not answer such questions from memory -- you "
        "will get the detail subtly wrong, and fees and legal timeframes are not things to "
        "be approximate about."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "question": {
                "type": "string",
                "description": "The caller's question, in their own words.",
            }
        },
        "required": ["question"],
    },
}


def _run_search_company_info(question: str = "") -> ToolOutcome:
    from crm import knowledge as knowledge_module

    entries = search.search_knowledge(question)
    if not entries:
        return ToolOutcome(
            "NO MATCH. Nothing in the agency knowledge base answers that. Say you'd rather "
            "have the agent answer it properly than guess, and offer to take their details "
            "for a call back. Do not improvise an answer."
        )
    separator = "\n\n"
    return ToolOutcome(separator.join(knowledge_module.display(e) for e in entries))


# --- Registry -----------------------------------------------------------------

TOOL_SPECS = [SEARCH_LISTINGS, LOOKUP_LISTING, SEARCH_COMPANY_INFO, UPDATE_LISTING_INTEREST]

_IMPLEMENTATIONS = {
    "search_listings": _run_search_listings,
    "lookup_listing": _run_lookup_listing,
    "search_company_info": _run_search_company_info,
    "update_listing_interest": _run_update_listing_interest,
}

# Tools that act on the current call and need its id injected. The model never supplies
# call_id -- it has no business knowing it, and could get it wrong.
_CALL_SCOPED = {"update_listing_interest"}

TOOL_NAMES = [spec["name"] for spec in TOOL_SPECS]


def dispatch(name: str, arguments: dict, call_id: str | None = None) -> ToolOutcome:
    """Run a tool by name. Never raises -- a broken tool must not drop a live call."""
    fn = _IMPLEMENTATIONS.get(name)
    if fn is None:
        log.warning("model called unknown tool %r", name)
        return ToolOutcome(f"ERROR: no such tool {name!r}.")

    args = dict(arguments or {})
    if name in _CALL_SCOPED:
        args["_call_id"] = call_id

    try:
        log.info("tool %s(%s)", name, arguments)
        return fn(**args)
    except TypeError as exc:
        # Wrong or unexpected arguments from the model: tell it, let it retry.
        log.warning("bad arguments for %s: %s", name, exc)
        return ToolOutcome(
            f"ERROR: invalid arguments for {name}: {exc}. Check the schema and try again."
        )
    except Exception as exc:
        log.exception("tool %s failed", name)
        return ToolOutcome(
            f"ERROR: {name} failed ({type(exc).__name__}). Apologise and offer to take a message."
        )
