"""The creative spec: what a post's picture is allowed to be, decided in code.

Follows the Real Estate Social Creative Playbook (October 2026). The campaign agent writes,
per post, a creative family, a short headline, a micro label, an owner-facing photo note
(`image_brief`) and a separate machine-facing prompt (`image_prompt`). Everything that is
*policy* -- which sources may supply the picture, whether an AI image may stand in at all,
which layout it gets, what disclosure it carries -- is decided here from that family and the
campaign type, never taken from the model's own output. The agent can ask for a photo; it
cannot grant itself permission to fake one.

The policy, in one table (`source_chain`):

    family      real source tried first           AI illustration allowed?
    offer       the campaign's uploaded photos    never (it's the thing being sold)
    proof       the campaign's uploaded photos    never (results must be real)
    people      the business's office/team photos never (no invented staff)
    local       the business's local photos       yes, unnamed and labelled -- not in a
                                                  listing campaign
    advice      --                                yes, labelled -- not in a listing campaign
    insight     --                                no: a designed graphic

Anything with no permitted source becomes a designed brand graphic -- an honest, finished
format of its own, never a placeholder.

Two rules from NSW Fair Trading's advertising guidance for property agents are applied by
the renderer through `labels_for`: a photo of the area rather than the property carries
"Location shot" when it appears in a listing campaign, and an AI-generated background is
labelled "AI-generated illustration" (the playbook's provenance advice -- the composite we
publish loses the generator's own metadata, so the disclosure has to be visible).
"""

from __future__ import annotations

import re

from campaigns.playbooks import REQUIRES_REAL_PHOTO

# Six creative families (playbook section 7), named so they read for any industry -- a
# listed house, a menu item and a finished bathroom are all the "offer".
FAMILIES: dict[str, str] = {
    "offer": "the specific thing being sold -- the listed property itself (new listing, open "
             "home, price update, auction). Shown only in the customer's own photos.",
    "local": "the neighbourhood and its life -- streets, parks, cafés, the water, a weekend.",
    "insight": "what the market is doing, in the customer's own figures, or with none.",
    "advice": "buyer or seller advice -- tips, checklists, what to look for, how to prepare.",
    "people": "the business itself -- the team, the office, how they work. Shown only in the "
              "business's own photos.",
    "proof": "results and social proof -- just sold, a campaign story, a client outcome. Shown "
             "only in the customer's own photos.",
}
FAMILY_NAMES: list[str] = list(FAMILIES)
VISUALS: list[str] = ["photo", "graphic"]

# Where a real picture for each family comes from: "campaign" is the listing's own photos
# (media/uploads.py), the rest are brand-kit kinds (brand.py).
REAL_SOURCES: dict[str, tuple[str, ...]] = {
    "offer": ("campaign",),
    "proof": ("campaign",),
    "people": ("office", "team"),
    "local": ("locality",),
    "advice": (),
    "insight": (),
}
AI_ALLOWED_FAMILIES = frozenset({"local", "advice"})

AI_LABEL = "AI-generated illustration"
LOCATION_LABEL = "Location shot"

PHOTO_LAYOUTS = ("photo_lower", "photo_frame", "photo_upper", "photo_band")
GRAPHIC_LAYOUTS = ("graphic_statement", "graphic_paper", "graphic_frame")
POINTS_LAYOUT = "graphic_points"

# Where the headline will sit, so a generated image can leave that part of the frame calm.
# Band and frame layouts set their text off the photo, so they only need a centred subject.
COMPOSITION_HINTS: dict[str, str] = {
    "photo_lower": "Keep the lower third of the frame calm, darker and low in detail -- it "
                   "will carry overlaid headline typography. Main subject in the upper two "
                   "thirds.",
    "photo_upper": "Keep the upper third of the frame calm and uncluttered (open sky, a plain "
                   "wall, soft foliage) -- it will carry overlaid headline typography. Main "
                   "subject in the lower two thirds.",
    "photo_band": "Centre the main subject with breathing room on every side; the image will "
                  "be cropped slightly wider than it is tall.",
    "photo_frame": "Centre the main subject with breathing room on every side; the image will "
                   "be cropped slightly wider than it is tall.",
}

# Carousels (Instagram only; Facebook and Google show the cover). The agent decides per post;
# the cover is the post's own image, then 2-6 slides: a real photo where one exists and the
# slide asks for it, otherwise a designed text slide. Zernio allows up to 10 items.
FORMATS = ["single", "carousel"]
SLIDE_PICTURES = ["photo", "none"]
CAROUSEL_MIN_SLIDES, CAROUSEL_MAX_SLIDES = 2, 6
SLIDE_TITLE_MAX_CHARS = 56
SLIDE_BODY_MAX_CHARS = 160

# Photo requests: the agent may ask the owner for one specific real photo per post, and says
# up front what happens if they skip it -- "keep" the post as it is (a graphic or an
# illustration), or "rewrite" it, which hands the day back to the agent.
IF_NO_PHOTO = ["keep", "rewrite"]
PHOTO_REQUEST_MAX = 200


def upload_target(spec: dict) -> tuple[str, str]:
    """Where a photo uploaded in answer to a post's request belongs, so it's reused where it
    can be: the listing's own photos, the business's team/office/local photos (every later
    campaign gets them too), or -- for anything else -- that one post."""
    family = spec.get("family")
    if family in ("offer", "proof"):
        return "campaign", ""
    if family == "people":
        return "brand", "office" if "office" in (spec.get("photo_request") or "").lower() else "team"
    if family == "local":
        return "brand", "locality"
    return "post", ""


MICRO_LABEL_MAX = 28
# The agent is asked for 2-6 words; the hard limit is looser so posts saved under the old
# 3-8 word guidance can still have their captions edited without tripping it.
HEADLINE_MAX_WORDS = 8
HEADLINE_MAX_CHARS = 56
KEY_POINTS_MAX = 3
KEY_POINT_MAX_CHARS = 60


def ai_allowed(family: str, campaign_type: str) -> bool:
    """Whether an AI illustration may stand in for this post's picture. Never in a campaign
    about an actual property: a buyer can't tell an illustrative kitchen in a "new listing"
    campaign from the listing's own kitchen, whatever the caption says."""
    return family in AI_ALLOWED_FAMILIES and campaign_type not in REQUIRES_REAL_PHOTO


def labels_for(*, source: str, family: str, campaign_type: str) -> list[str]:
    """Disclosure printed on the image itself."""
    if source == "ai_generated":
        return [AI_LABEL]
    if source == "business_photo" and family == "local" and campaign_type in REQUIRES_REAL_PHOTO:
        return [LOCATION_LABEL]
    return []


def _planned_photo(post: dict, campaign_type: str) -> bool:
    """Whether a post is expected to carry a picture with no uploads at all -- i.e. it may
    be illustrated. Everything else is planned as a graphic until real photos arrive."""
    spec = post.get("creative") or {}
    return spec.get("visual") != "graphic" and ai_allowed(spec.get("family", ""), campaign_type)


def layout_for(post: dict, *, photo: bool, siblings: list[dict] | None = None,
               campaign_type: str = "") -> str:
    """A layout for this post -- the playbook's "do not repeat the same text stack on every
    post". Deterministic, so a re-render lands in the same place.

    With the campaign's posts (`siblings`), layouts rotate by the post's position among the
    posts planned the same way -- the 1st, 2nd, 3rd... illustrated post, or graphic -- so
    neighbouring photos never share a layout and neither do neighbouring graphics, however
    the two kinds interleave across the days. A list post always gets the points layout.
    Without siblings (or for a post that turned out differently from its plan, e.g. a
    people post once team photos exist), a day-based rotation that still differs on
    consecutive days and on days two apart."""
    creative = post.get("creative") or {}
    if not photo and creative.get("key_points"):
        return POINTS_LAYOUT
    layouts = PHOTO_LAYOUTS if photo else GRAPHIC_LAYOUTS
    day = int(post.get("day") or 1)
    if siblings:
        group = sorted(int(s.get("day") or 1) for s in siblings
                       if _planned_photo(s, campaign_type) == photo
                       and not (not photo and (s.get("creative") or {}).get("key_points")))
        if day in group:
            return layouts[group.index(day) % len(layouts)]
    n = day - 1
    return layouts[(n + n // 2) % len(layouts)] if photo else layouts[n % len(layouts)]


# Briefs written before the creative spec existed were notes to the owner ("your own team
# photo...") passed straight to the image model -- which drew invented staff and fake signs.
_ABOUT_THE_BUSINESS = re.compile(
    r"\b(team|staff|office|shop ?front|storefront|contact details|headshots?|portraits?|agents?)\b",
    re.I)
_OWNER_NOTE = re.compile(r"^(your own|use your own|a real)\s+", re.I)


def legacy_creative(post: dict, campaign_type: str) -> dict:
    """A creative spec for a post saved before the agent wrote one, inferred as safely as the
    old fields allow: listing campaigns are the offer, market updates are insight graphics,
    anything about the business itself is people (real photos or a graphic, never AI), and
    the rest is illustrative advice."""
    brief = " ".join((post.get("image_brief") or "").split())
    if campaign_type in REQUIRES_REAL_PHOTO:
        family = "offer"
    elif campaign_type == "market_update":
        family = "insight"
    elif _ABOUT_THE_BUSINESS.search(brief):
        family = "people"
    else:
        family = "advice"
    return {
        "family": family,
        "visual": "graphic" if family == "insight" else "photo",
        "micro_label": (post.get("angle") or "").upper()[:MICRO_LABEL_MAX],
        "key_points": [],
        "image_prompt": _OWNER_NOTE.sub("", brief),
    }


def creative_of(post: dict, campaign_type: str) -> dict:
    """The post's creative spec, filling in a legacy one if it predates the spec."""
    return post.get("creative") or legacy_creative(post, campaign_type)


def place_names(profile: dict) -> list[str]:
    """Names an image prompt must not use: the business, its suburbs, its people. An image
    model asked for "Balmain" draws a plausible street that isn't Balmain; asked for the
    business or a team member, it invents them."""
    names = [profile.get("name") or "", profile.get("suburb") or ""]
    names += list(profile.get("areas_served") or [])
    names += [m.get("name", "") for m in (profile.get("team") or []) if isinstance(m, dict)]
    out = []
    for n in names:
        n = n.strip()
        if len(n) >= 3 and n.lower() not in {x.lower() for x in out}:
            out.append(n)
    return out


def named_in_prompt(prompt: str, profile: dict) -> list[str]:
    low = prompt.lower()
    return [n for n in place_names(profile)
            if re.search(r"(?<![a-z])" + re.escape(n.lower()) + r"(?![a-z])", low)]
