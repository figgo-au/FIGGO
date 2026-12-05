"""From what the owner chose to the pieces to make, and what to search for each.

A listing request (listing_requests.py; the choices from the Add product steps) becomes a
list of pieces: one per picture or reel. Then want_for() says, in words, what each piece is
and what product it's for, which is what the prompt search looks for (search.py).

    profile image      1 piece, square (1:1), its template or "FIGGO chooses"
    Instagram          1 piece per template chosen (up to 3), or 1 when FIGGO chooses; 4:5
    Facebook           the same as Instagram, unless "use the same pictures as Instagram"
                       is ticked: then nothing extra is made and Instagram's are reused
    product reel       1 video, in the shape and length the owner chose (9:16 and
                       REEL_SECONDS unless they chose), made from the product photos
"""

from __future__ import annotations

from dataclasses import dataclass

import businesses
from agent.search import Want, template_words

SHAPES = {"profile": "1:1", "instagram": "4:5", "facebook": "4:5", "reel": "9:16"}
REEL_SECONDS = 6

# What each place is for, in the words a prompt sheet uses.
PLACE_WORDS = {
    "profile": "profile image website thumbnail product listing catalogue",
    "instagram": "instagram post poster social media feed",
    "facebook": "facebook post poster social media feed",
    "reel": "reel short vertical product video",
}

# Templates that show an offer, so a piece made from them carries it. The same as needsOffer
# in frontend/src/lib/listingChoices.ts, until templates come from the server (the templates
# work after the real prompt sheet: docs/HANDOVER_PROMPT_SHEET.md).
NEEDS_OFFER = frozenset({"sale_post"})

# How much of the owner's description goes into the search (the start says what it is).
DESCRIPTION_WORDS = 60


@dataclass(frozen=True)
class Piece:
    id: str                          # "profile", "instagram-1", "instagram-2", "reel"...
    place: str                       # profile, instagram, facebook or reel
    output: str                      # image or video
    aspect_ratio: str
    template: str | None             # None: FIGGO chooses
    note: str = ""                   # the owner's words for this place
    logo: bool = False               # add the business's name (and logo, once there is one)
    offer: str | None = None         # the offer exactly as the owner wrote it
    also_for: tuple[str, ...] = ()   # other places that reuse this piece ("facebook")
    seconds: int | None = None       # video only


def pieces_from(choices: dict) -> list[Piece]:
    """The pieces a saved request asks for, in a stable order. `choices` is what
    ListingRequestIn saved (app.py), already checked when it was saved."""
    pictures = {p["platform"]: p for p in choices.get("pictures") or []}
    offer = (choices.get("offer") or {}).get("text") or None
    facebook_reuses = bool(pictures.get("facebook", {}).get("same_as_instagram")) and "instagram" in pictures

    pieces: list[Piece] = []
    for place in ("profile", "instagram", "facebook"):
        choice = pictures.get(place)
        if choice is None or (place == "facebook" and facebook_reuses):
            continue
        templates = list(choice.get("templates") or []) or [None]
        if place == "profile":
            templates = templates[:1]
        for n, template in enumerate(templates, start=1):
            pieces.append(Piece(
                id=place if place == "profile" else f"{place}-{n}",
                place=place, output="image", aspect_ratio=SHAPES[place], template=template,
                note=(choice.get("note") or "").strip(), logo=bool(choice.get("logo")),
                offer=offer if template in NEEDS_OFFER else None,
                also_for=("facebook",) if place == "instagram" and facebook_reuses else ()))

    reel = choices.get("reel")
    if reel is not None:
        template = (reel.get("templates") or [None])[0]
        pieces.append(Piece(
            id="reel", place="reel", output="video",
            aspect_ratio=reel.get("aspect_ratio") or SHAPES["reel"], template=template,
            note=(reel.get("note") or "").strip(), logo=bool(reel.get("logo")),
            seconds=int(reel.get("seconds") or REEL_SECONDS)))
    return pieces


def kind_label(business: dict) -> str:
    """The kind of business in words: "Beauty & Wellness"."""
    return business.get("category_label") or businesses.CATEGORIES.get(business.get("category", ""), "")


def product_words(product: dict, business: dict) -> str:
    """What the product is, in words: its name, category, the start of its description, what
    makes it special, and the kind of business."""
    description = " ".join((product.get("description") or "").split()[:DESCRIPTION_WORDS])
    features = " ".join(product.get("features") or [])
    return " ".join(part for part in (product.get("name", ""), product.get("category", ""),
                                      description, features, kind_label(business)) if part)


def want_for(piece: Piece, product: dict, business: dict) -> Want:
    """What the prompt search looks for, for one piece."""
    job = PLACE_WORDS[piece.place]
    if piece.template:
        job += " " + template_words(piece.template)
    if piece.offer:
        job += " sale offer poster"
    # Real estate: only prompts about property. A scene from another industry would invent
    # things around a real property (docs/AGENT_DESIGN.md, guardrails).
    require = ("property",) if business.get("category") == "real_estate" else ()
    return Want(output=piece.output, job=job, product=product_words(product, business),
                look=piece.note, template=piece.template, aspect_ratio=piece.aspect_ratio,
                offer=piece.offer is not None, require=require)
