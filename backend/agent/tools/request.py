"""save_request: the agent drafts or changes what FIGGO will make for the product.

What the agent saves is a **listing request**: the same thing the Add product pages save
(listing_requests.py), so the page and the conversation always show the same plan. It says
which pictures to make (profile, Instagram, Facebook; a style or two for each, a note, the
logo), the offer for a sale post, and whether to make a product reel. Saving again replaces
the product's waiting request, so every change the owner asks for is one more call.

Nothing is made here and nothing is spent: the pictures and the reel are made only after the
owner approves the request (a later step). The result tells the model what each piece will
be and the monthly credits making them would use, so it can tell the owner before they
approve.

Checked in code before saving:
    - the styles fit the place (profile styles for the profile image, post styles for posts)
    - a sale post needs the owner's offer, confirmed by them as a real one
    - every figure in the offer is the owner's own (rules.figures_not_given)
    - no unchecked claims in the offer or the notes (rules.claims_in)
    - then the same checks as the page (listing_requests.ListingRequestIn)

The style lists match the page's (frontend/src/lib/listingChoices.ts; a test checks the ids).
"""

from __future__ import annotations

from pydantic import ValidationError

import listing_requests
import products
from agent import credits, rules
from agent.pieces import NEEDS_OFFER, Piece, pieces_from
from agent.tools import Tool, ToolContext, ToolRefused

# The styles, as the page names and describes them.
PROFILE_STYLES = {
    "clean_studio": "Clean studio: on a plain, bright background, like a shop photo",
    "natural_setting": "In a setting: on a surface that suits it, in soft light",
    "flat_lay": "Flat lay: seen from above, with a few simple props",
    "close_up": "Close-up: the details and texture, up close",
}
POST_STYLES = {
    "hero_poster": "Hero poster: the product big and bold, with its name",
    "sale_post": "Sale post: the owner's offer, front and centre (needs a real offer)",
    "lifestyle": "Lifestyle: in a scene that suits it",
    "product_info": "Product info: the product with a few key points",
    "new_arrival": "New arrival: tells people it has just arrived",
}
REEL_STYLES = {
    "slow_push_in": "Slow push-in: the camera moves slowly closer to the product",
    "gentle_turn": "Gentle turn: the product turns a little, as if on a display stand",
    "light_sweep": "Light sweep: a soft band of light glides across it",
    "soft_reveal": "Soft reveal: it comes into focus from a soft blur",
    "float": "Float: it floats gently above a clean background",
    "scene_pan": "Scene pan: the camera glides past it, in a setting that suits it",
}
STYLES_FOR = {"profile": PROFILE_STYLES, "instagram": POST_STYLES, "facebook": POST_STYLES}
MAX_STYLES = {"profile": 1, "instagram": 3, "facebook": 3}

SHAPE_WORDS = {"1:1": "square", "4:5": "portrait (4:5)", "9:16": "vertical (9:16)",
               "16:9": "wide (16:9)"}


def _listed(styles: dict[str, str]) -> str:
    return "; ".join(f"{key} ({text})" for key, text in styles.items())


PARAMETERS = {
    "type": "object",
    "properties": {
        "pictures": {
            "type": "array",
            "description": "The places to make pictures for, each at most once. Empty for a reel only.",
            "items": {
                "type": "object",
                "properties": {
                    "place": {"type": "string", "enum": list(STYLES_FOR)},
                    "styles": {
                        "type": "array",
                        "items": {"type": "string", "enum": [*PROFILE_STYLES, *POST_STYLES]},
                        "description": ("One picture is made per style. Empty: FIGGO chooses one. "
                                        "Profile: at most 1, from the profile styles. Instagram and "
                                        "Facebook: at most 3, from the post styles."),
                    },
                    "same_as_instagram": {
                        "type": "boolean",
                        "description": ("Facebook only, when Instagram is chosen too: reuse "
                                        "Instagram's pictures and make nothing extra. Otherwise false."),
                    },
                    "note": {"type": "string",
                             "description": "The owner's wishes for these pictures, in their words. Empty if none."},
                    "logo": {"type": "boolean",
                             "description": "Add the business's name (and logo) where it suits."},
                },
                "required": ["place", "styles", "same_as_instagram", "note", "logo"],
                "additionalProperties": False,
            },
        },
        "offer": {
            "type": ["object", "null"],
            "description": "Only with a sale_post style: the offer exactly as the owner wrote it. Otherwise null.",
            "properties": {
                "text": {"type": "string", "description": "At most 120 characters."},
                "owner_confirmed_real": {
                    "type": "boolean",
                    "description": ("True only if the owner said in this conversation that the "
                                    "offer is real (and any 'was' price is one it really sold at)."),
                },
            },
            "required": ["text", "owner_confirmed_real"],
            "additionalProperties": False,
        },
        "reel": {
            "type": ["object", "null"],
            "description": "A short product video with sound, or null for none.",
            "properties": {
                "style": {"type": ["string", "null"], "enum": [*REEL_STYLES, None],
                          "description": "null: FIGGO chooses."},
                "note": {"type": "string", "description": "The owner's wishes for the reel. Empty if none."},
                "logo": {"type": "boolean"},
                "seconds": {"type": "integer", "enum": list(listing_requests.REEL_SECONDS),
                            "description": "How long. 6 unless the owner wants otherwise; each "
                                           "second uses one of the month's reel seconds."},
                "aspect_ratio": {"type": "string", "enum": list(listing_requests.REEL_SHAPES),
                                 "description": "9:16 vertical (Reels, Stories; the usual), 1:1 "
                                                "square, or 16:9 wide."},
            },
            "required": ["style", "note", "logo", "seconds", "aspect_ratio"],
            "additionalProperties": False,
        },
    },
    "required": ["pictures", "offer", "reel"],
    "additionalProperties": False,
}

DESCRIPTION = (
    "Save what FIGGO will make for this product: pictures for its profile, Instagram and "
    "Facebook, and an optional product reel. It replaces the plan saved before, so use it "
    "for every change too, always with the whole plan. Nothing is made or charged until the "
    "owner approves the plan in the app. Returns each piece and the monthly credits it would "
    "use (each picture is 1 credit; a reel uses 1 per second). "
    f"Profile styles: {_listed(PROFILE_STYLES)}. Post styles (Instagram, Facebook): "
    f"{_listed(POST_STYLES)}. Reel styles: {_listed(REEL_STYLES)}.")


def _choices(arguments: dict) -> dict:
    """The tool's arguments as a listing request's choices, checked for what the page's
    model can't know: styles per place, the offer and its figures."""
    pictures = []
    for p in arguments.get("pictures") or []:
        place, styles = p["place"], list(p.get("styles") or [])
        wrong = [s for s in styles if s not in STYLES_FOR[place]]
        if wrong:
            raise ToolRefused(f"{', '.join(wrong)} isn't a style for {place}. Use: "
                              f"{', '.join(STYLES_FOR[place])}")
        if len(styles) > MAX_STYLES[place]:
            raise ToolRefused(f"{place} takes at most {MAX_STYLES[place]} style(s)")
        pictures.append({"platform": place, "same_as_instagram": bool(p.get("same_as_instagram")),
                         "templates": styles, "note": p.get("note") or "", "logo": bool(p.get("logo"))})

    reel = arguments.get("reel")
    if reel is not None:
        reel = {"templates": [reel["style"]] if reel.get("style") else [],
                "note": reel.get("note") or "", "logo": bool(reel.get("logo")),
                "seconds": reel.get("seconds") or 6, "aspect_ratio": reel.get("aspect_ratio") or "9:16"}
    return {"pictures": pictures, "offer": arguments.get("offer"), "reel": reel}


def _needs_offer(choices: dict) -> bool:
    return any(t in NEEDS_OFFER for p in choices["pictures"] if not p["same_as_instagram"]
               for t in p["templates"])


def _check_offer(choices: dict, ctx: ToolContext, product: dict) -> dict | None:
    """The offer to save, or None. Refuses one that's missing, unconfirmed or invented."""
    offer = choices["offer"]
    if not _needs_offer(choices):
        return None                                  # as the page does: only a sale post shows it
    if not offer or not (offer.get("text") or "").strip():
        raise ToolRefused("a sale post shows the owner's offer: ask for it, in their own words, "
                          "and whether it's a real offer")
    if not offer.get("owner_confirmed_real"):
        raise ToolRefused("ask the owner to confirm the offer is real (and that any 'was' price "
                          "is one the product really sold at) before saving it")
    given = " ".join([ctx.owner_words, product.get("name") or "", product.get("price_text") or ""])
    invented = rules.figures_not_given(offer["text"], given)
    if invented:
        raise ToolRefused(f"the offer has figures the owner didn't give ({', '.join(invented)}). "
                          "Use only the owner's own figures, or ask them")
    return {"text": offer["text"], "confirmed": True}


def _check_claims(choices: dict) -> None:
    texts = [choices["offer"]["text"] if choices["offer"] else ""]
    texts += [p["note"] for p in choices["pictures"]]
    texts += [choices["reel"]["note"]] if choices["reel"] else []
    found = sorted({claim for text in texts for claim in rules.claims_in(text)})
    if found:
        raise ToolRefused(f"FIGGO can't make claims it can't check ({', '.join(found)}). "
                          "Leave them out, or reword them as the owner's plain facts")


def _plain_error(exc: ValidationError) -> str:
    first = exc.errors()[0]
    where = ".".join(str(part) for part in first.get("loc", ()))
    message = str(first.get("msg", "not valid")).removeprefix("Value error, ")
    return f"{where}: {message}" if where else message


def _describe(piece: Piece) -> dict:
    styles = {**PROFILE_STYLES, **POST_STYLES, **REEL_STYLES}
    described = {
        "id": piece.id, "kind": "reel" if piece.output == "video" else "picture",
        "for": [piece.place, *piece.also_for], "shape": SHAPE_WORDS[piece.aspect_ratio],
        "style": styles[piece.template].split(":")[0] if piece.template else "FIGGO chooses",
        "note": piece.note, "logo": piece.logo,
    }
    if piece.offer:
        described["offer"] = piece.offer
    if piece.seconds:
        described["seconds"] = piece.seconds
    return described


def credits_needed(pieces: list[Piece]) -> dict:
    need = credits.needed([(p.output, p.seconds) for p in pieces])
    return {"pictures": need[credits.IMAGE], "reel_seconds": need[credits.VIDEO]}


def save_request(ctx: ToolContext, arguments: dict) -> dict:
    product = products.get(ctx.business_id, ctx.product_id)
    if product is None:
        raise ToolRefused("the product this conversation is about no longer exists")
    if not ctx.user_id:
        raise ToolRefused("this conversation has no signed-in person to save the plan for")

    choices = _choices(arguments)
    choices["offer"] = _check_offer(choices, ctx, product)
    _check_claims(choices)
    try:
        checked = listing_requests.ListingRequestIn(**choices).model_dump()
    except ValidationError as exc:
        raise ToolRefused(_plain_error(exc)) from None

    saved = listing_requests.save(ctx.business_id, ctx.product_id, ctx.user_id, checked)
    pieces = pieces_from(checked)
    return {
        "saved": True,
        "request_id": saved["id"],
        "pieces": [_describe(p) for p in pieces],
        "credits_needed": credits_needed(pieces),
        "credits_left_this_month": {k: v["left"] for k, v in credits.summary(ctx.business_id).items()
                                    if k in ("pictures", "reel_seconds")},
        "next": ("Nothing is made or charged yet. In the Pictures and reel panel the owner "
                 "presses 'Write the prompts' to read the prompt for each piece, then chooses "
                 "which to make. Credits are used only for the ones they make."),
    }


SAVE_REQUEST = Tool(
    name="save_request",
    description=DESCRIPTION,
    parameters=PARAMETERS,
    run=save_request,
    status="Saving your plan…",
)
