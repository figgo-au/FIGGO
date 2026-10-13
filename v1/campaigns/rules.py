"""Deterministic checks a campaign must pass before it can be saved.

`save_campaign` runs `validate_campaign` and refuses to save while anything fails, handing
the list of problems back to the agent to fix. So the agent cannot produce a campaign that
breaks a platform limit or a compliance rule. It can only keep revising until it passes.

Everything here is plain code, not a model call: it is fast, free, and gives the same answer
every time.
"""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta

from campaigns import creative
from contracts import PLATFORMS

INSTAGRAM_CAPTION_MAX = 2200        # includes hashtags; Zernio rejects above this (tested)
GOOGLE_BUSINESS_MAX = 1500
FACEBOOK_MAX = 5000                 # far below Facebook's own cap; keeps posts readable
HASHTAGS_MIN, HASHTAGS_MAX = 3, 5   # Instagram's own guidance is 3-5
MAX_DAYS = 14
FIRST_POST_LEAD = timedelta(minutes=10)

# Claims that create legal exposure under Australian Consumer Law, or step toward
# financial-product advice. Matched case-insensitively as whole phrases.
BANNED_CLAIMS: dict[str, str] = {
    "guarantee": "no guarantees (misleading conduct risk)",
    "guaranteed": "no guarantees (misleading conduct risk)",
    "risk-free": "no 'risk-free' claims",
    "risk free": "no 'risk-free' claims",
    "can't lose": "no 'can't lose' claims",
    "will increase in value": "no predictions of capital growth",
    "prices will rise": "no predictions of price movement",
    "prices will go up": "no predictions of price movement",
    "sure thing": "no certainty claims",
    "won't last": "no manufactured urgency",
}

_HASHTAG = re.compile(r"^#[A-Za-z0-9_]+$")
_TIME = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
_MULT = {"k": 1e3, "m": 1e6, "million": 1e6, "b": 1e9, "bn": 1e9, "billion": 1e9}
_NUM = r"\d[\d,]*(?:\.\d+)?"
_MONEY_IN_COPY = re.compile(r"\$\s?(" + _NUM + r")\s*(k|m|million|bn|b|billion)?\b", re.I)
_PCT_IN_COPY = re.compile(r"(" + _NUM + r")\s?(?:%|per ?cent)", re.I)
_ANY_NUM = re.compile(r"(" + _NUM + r")\s*(k|m|million|bn|b|billion)?\b", re.I)


def _to_float(raw: str) -> float:
    return float(raw.replace(",", ""))


def source_numbers(text: str) -> set[float]:
    """Every figure the customer (or the profile) actually supplied.

    Generous on purpose: both the bare number and its multiplied value count, so a customer
    writing "2.1-2.3m" makes "$2.1m" and "$2,100,000" acceptable in the copy.
    """
    found: set[float] = set()
    for raw, mult in _ANY_NUM.findall(text):
        n = _to_float(raw)
        found.add(n)
        if mult:
            found.add(n * _MULT[mult.lower()])
    # A multiplier after a range applies to both ends: "2.1-2.3m" -> 2.1m and 2.3m.
    for a, b, mult in re.findall(
        r"(" + _NUM + r")\s*(?:-|–|—|to)\s*\$?(" + _NUM + r")\s*(k|m|million|bn|b|billion)\b",
        text, re.I,
    ):
        for raw in (a, b):
            found.add(_to_float(raw) * _MULT[mult.lower()])
    return found


def unverified_figures(copy: str, supplied: set[float]) -> list[str]:
    """Dollar amounts and percentages in the copy that the customer never gave us.

    Only money and percentages are checked. Those are the figures that make a real estate
    post misleading ("prices fell 12.4%"). Bedroom counts and times are not.
    """
    bad = []
    for raw, mult in _MONEY_IN_COPY.findall(copy):
        n = _to_float(raw)
        value = n * _MULT[mult.lower()] if mult else n
        if n not in supplied and value not in supplied:
            bad.append(f"${raw}{mult or ''}")
    for raw in _PCT_IN_COPY.findall(copy):
        if _to_float(raw) not in supplied:
            bad.append(f"{raw}%")
    return bad


OWN_HASHTAGS_MAX = 30   # Instagram's own cap; an owner's own post isn't held to our 3-5 house style


def validate_own_post(post: dict, *, source_text: str | None = None, story: bool = False) -> list[str]:
    """Checks for a post the owner writes and places themselves (New post, content/compose.py).

    Their words are the source, so there's no "figures you didn't give us" check on what
    they typed -- pass `source_text` to run it, which content/compose.py does on words the
    AI wrote for them. What still applies to everyone: each platform's limits, hashtag
    shape, words that fit on the picture, and the banned claims, which are about the law,
    not about who typed them. A Story shows no caption, so with `story` Instagram and
    Facebook don't need one."""
    errors: list[str] = []
    platforms = post.get("platforms") or []
    tags = post.get("hashtags") or []
    if "instagram" in platforms:
        if not story and not (post.get("instagram_caption") or "").strip():
            errors.append("Write a caption for Instagram.")
        if len(tags) > OWN_HASHTAGS_MAX:
            errors.append(f"Instagram allows up to {OWN_HASHTAGS_MAX} hashtags; there are {len(tags)}.")
        bad_tags = [t for t in tags if not _HASHTAG.match(t)]
        if bad_tags:
            errors.append(f"Hashtags must be '#Word' with no spaces or punctuation: {' '.join(bad_tags)}.")
        full = instagram_text({**post, "instagram_caption": post.get("instagram_caption") or ""})
        if len(full) > INSTAGRAM_CAPTION_MAX:
            errors.append(f"The Instagram caption plus hashtags is {len(full)} characters; the limit is "
                          f"{INSTAGRAM_CAPTION_MAX}.")
    if "facebook" in platforms:
        if not story and not (post.get("facebook_post") or "").strip():
            errors.append("Write something for Facebook.")
        elif len(post.get("facebook_post") or "") > FACEBOOK_MAX:
            errors.append(f"The Facebook post is over {FACEBOOK_MAX} characters.")
    if "google_business" in platforms:
        text = post.get("google_business_post") or ""
        if not text.strip():
            errors.append("Write something for Google Business Profile.")
        elif len(text) > GOOGLE_BUSINESS_MAX:
            errors.append(f"The Google Business post is {len(text)} characters; the limit is {GOOGLE_BUSINESS_MAX}.")
    headline = " ".join((post.get("image_headline") or "").split())
    if len(headline) > creative.HEADLINE_MAX_CHARS or len(headline.split()) > creative.HEADLINE_MAX_WORDS:
        errors.append(f"The words on the picture need to be short: up to {creative.HEADLINE_MAX_WORDS} words, "
                      f"under {creative.HEADLINE_MAX_CHARS} characters.")
    copy = " ".join([post.get("instagram_caption") or "", post.get("facebook_post") or "",
                     post.get("google_business_post") or "", headline])
    for problem in _banned(copy):
        errors.append(f"Remove {problem}.")
    if source_text is not None:
        invented = unverified_figures(copy, source_numbers(source_text))
        if invented:
            errors.append(f"These figures aren't in what you told us, so they can't be posted as fact: "
                          f"{', '.join(invented)}.")
    return errors


def _banned(copy: str) -> list[str]:
    low = copy.lower()
    return [f"'{phrase}' — {why}" for phrase, why in BANNED_CLAIMS.items()
            if re.search(r"(?<![a-z])" + re.escape(phrase) + r"(?![a-z])", low)]


def _spec(post: dict, name: str, default=None):
    """A creative field, wherever it lives: top-level in what the agent submits, inside
    `creative` on a stored post."""
    if name in post:
        return post[name]
    return (post.get("creative") or {}).get(name, default)


def image_text(post: dict) -> str:
    """Every word that will be set on the image itself, carousel slides included."""
    points = _spec(post, "key_points") or []
    slides = [f"{x.get('title', '')} {x.get('body', '')}" for x in (_spec(post, "slides") or [])]
    return " ".join([post.get("image_headline") or "", _spec(post, "micro_label") or "",
                     *points, *slides])


def creative_errors(post: dict, *, profile: dict | None = None) -> list[str]:
    """The creative spec's own limits: what fits on the image, and an image prompt that
    doesn't ask a model to depict a real place, business or person."""
    errors: list[str] = []
    headline = " ".join((post.get("image_headline") or "").split())
    if not headline:
        errors.append("image_headline is empty.")
    elif (len(headline.split()) > creative.HEADLINE_MAX_WORDS
          or len(headline) > creative.HEADLINE_MAX_CHARS):
        errors.append(f"image_headline '{headline}' is too long to read at a glance -- 2 to 6 "
                      f"words, under {creative.HEADLINE_MAX_CHARS} characters.")
    micro = " ".join((_spec(post, "micro_label") or "").split())
    if len(micro) > creative.MICRO_LABEL_MAX:
        errors.append(f"micro_label '{micro}' is too long -- 1 to 3 words, under "
                      f"{creative.MICRO_LABEL_MAX} characters.")
    points = [x for x in (_spec(post, "key_points") or []) if x.strip()]
    if len(points) > creative.KEY_POINTS_MAX:
        errors.append(f"key_points has {len(points)} points; a graphic holds at most "
                      f"{creative.KEY_POINTS_MAX}.")
    long_points = [x for x in points if len(x) > creative.KEY_POINT_MAX_CHARS]
    if long_points:
        errors.append(f"key_points must each be under {creative.KEY_POINT_MAX_CHARS} "
                      f"characters: {long_points}.")
    fmt = _spec(post, "format") or "single"
    slides = _spec(post, "slides") or []
    if fmt == "carousel":
        if not creative.CAROUSEL_MIN_SLIDES <= len(slides) <= creative.CAROUSEL_MAX_SLIDES:
            errors.append(f"a carousel needs {creative.CAROUSEL_MIN_SLIDES}-"
                          f"{creative.CAROUSEL_MAX_SLIDES} slides after the cover; got {len(slides)}.")
        if "instagram" not in (post.get("platforms") or []):
            errors.append("a carousel only exists on Instagram -- add Instagram or make it single.")
        for i, slide in enumerate(slides, start=2):
            title = " ".join((slide.get("title") or "").split())
            if not title or len(title) > creative.SLIDE_TITLE_MAX_CHARS:
                errors.append(f"slide {i} needs a title under {creative.SLIDE_TITLE_MAX_CHARS} characters.")
            if len(slide.get("body") or "") > creative.SLIDE_BODY_MAX_CHARS:
                errors.append(f"slide {i}'s body is over {creative.SLIDE_BODY_MAX_CHARS} characters.")
    elif slides:
        errors.append("slides are only for a carousel -- leave them empty for a single post.")
    if len(_spec(post, "photo_request") or "") > creative.PHOTO_REQUEST_MAX:
        errors.append(f"photo_request must be one sentence, under {creative.PHOTO_REQUEST_MAX} characters.")
    family = _spec(post, "family") or post.get("creative_family")
    if family is not None and family not in creative.FAMILIES:
        errors.append(f"creative_family must be one of {', '.join(creative.FAMILY_NAMES)}.")
    if profile:
        named = creative.named_in_prompt(_spec(post, "image_prompt") or "", profile)
        if named:
            errors.append(
                f"image_prompt names {', '.join(named)}. An image model can't show a real "
                "place, business or person truthfully -- describe its character instead "
                "(e.g. 'leafy harbourside suburb with heritage terraces').")
    return errors


def instagram_text(post: dict) -> str:
    """The caption exactly as it will be published: body, blank line, hashtags."""
    tags = " ".join(post.get("hashtags") or [])
    return f"{post['instagram_caption'].strip()}\n\n{tags}".strip()


def validate_post_edit(post: dict, *, source_text: str) -> list[str]:
    """The same content checks `validate_campaign` runs per post, for a customer hand-editing
    one post's copy after the fact (`POST /api/posts/{id}/edit`).

    Deliberately narrower than the full campaign check: it has no sibling posts to compare
    against, so it cannot catch two days opening the same way. Everything that depends only
    on this post -- platform limits, hashtag shape, banned claims, and above all no invented
    price or percentage -- still applies. A hand-edited caption is not exempt from the reason
    these rules exist.
    """
    errors: list[str] = []
    platforms = post.get("platforms") or []
    supplied = source_numbers(source_text)
    tags = post.get("hashtags") or []

    if "instagram" in platforms:
        if not post.get("instagram_caption", "").strip():
            errors.append("Instagram is selected but the caption is empty.")
        if not HASHTAGS_MIN <= len(tags) <= HASHTAGS_MAX:
            errors.append(f"Use {HASHTAGS_MIN}-{HASHTAGS_MAX} hashtags; got {len(tags)}.")
        bad_tags = [t for t in tags if not _HASHTAG.match(t)]
        if bad_tags:
            errors.append(f"Hashtags must be '#Word' with no spaces or punctuation: {bad_tags}.")
        full = instagram_text(post)
        if len(full) > INSTAGRAM_CAPTION_MAX:
            errors.append(
                f"Instagram caption plus hashtags is {len(full)} characters; "
                f"the limit is {INSTAGRAM_CAPTION_MAX}. Shorten it."
            )

    if "facebook" in platforms:
        if not post.get("facebook_post", "").strip():
            errors.append("Facebook is selected but the post is empty.")
        elif len(post["facebook_post"]) > FACEBOOK_MAX:
            errors.append(f"Facebook post is over {FACEBOOK_MAX} characters.")

    if "google_business" in platforms:
        if not post.get("google_business_post", "").strip():
            errors.append("Google Business is selected but the post is empty.")
        elif len(post["google_business_post"]) > GOOGLE_BUSINESS_MAX:
            errors.append(
                f"Google Business post is {len(post['google_business_post'])} characters; "
                f"the limit is {GOOGLE_BUSINESS_MAX}."
            )

    errors.extend(e[0].upper() + e[1:] for e in creative_errors(post))
    copy = " ".join([post.get("instagram_caption", ""), post.get("facebook_post", ""),
                     post.get("google_business_post", ""), image_text(post)])
    for problem in _banned(copy):
        errors.append(f"Remove {problem}.")
    invented = unverified_figures(copy, supplied)
    if invented:
        errors.append(
            f"These figures don't appear anywhere in what you told us, so we can't post "
            f"them as fact: {', '.join(invented)}."
        )
    return errors


def validate_campaign(
    campaign: dict,
    *,
    now_local: datetime,
    source_text: str,
    profile: dict | None = None,
) -> list[str]:
    """Every problem with the campaign, as instructions the agent can act on. Empty = valid."""
    errors: list[str] = []
    posts = campaign.get("posts") or []
    today: date = now_local.date()
    supplied = source_numbers(source_text)

    if not 1 <= len(posts) <= MAX_DAYS:
        return [f"A campaign needs between 1 and {MAX_DAYS} posts; got {len(posts)}."]

    # --- Schedule: one post per day, consecutive, starting today -------------------
    days = [p.get("day") for p in posts]
    if sorted(days) != list(range(1, len(posts) + 1)):
        errors.append(f"Days must be 1..{len(posts)}, one post each; got {days}.")

    # Late in the evening there may be no slot left today, so tomorrow is allowed then.
    allowed_starts = {today} | ({today + timedelta(days=1)} if now_local.hour >= 22 else set())
    by_day = sorted(posts, key=lambda p: p.get("day") or 0)
    start: date | None = None

    for p in by_day:
        tag = f"Day {p.get('day')}"
        try:
            d = date.fromisoformat(p["date"])
        except (KeyError, ValueError):
            errors.append(f"{tag}: date must be YYYY-MM-DD, got {p.get('date')!r}.")
            continue
        if not _TIME.match(p.get("time", "")):
            errors.append(f"{tag}: time must be 24-hour HH:MM, got {p.get('time')!r}.")
            continue
        if start is None:
            start = d
            if d not in allowed_starts:
                errors.append(f"{tag}: the campaign must start today ({today.isoformat()}); got {d}.")
        elif d != start + timedelta(days=(p["day"] - 1)):
            errors.append(f"{tag}: dates must be consecutive; expected {start + timedelta(days=p['day'] - 1)}.")
        at = datetime.combine(d, datetime.strptime(p["time"], "%H:%M").time(), now_local.tzinfo)
        if at < now_local + FIRST_POST_LEAD:
            errors.append(
                f"{tag}: {d} {p['time']} is in the past or too soon — it's now "
                f"{now_local.strftime('%Y-%m-%d %H:%M')}. Pick a time at least 10 minutes out."
            )

    # --- Content, per post ---------------------------------------------------------
    openings: dict[str, int] = {}
    for p in by_day:
        tag = f"Day {p.get('day')}"
        platforms = p.get("platforms") or []
        if not platforms:
            errors.append(f"{tag}: choose at least one platform.")
        unknown = [x for x in platforms if x not in PLATFORMS]
        if unknown:
            errors.append(f"{tag}: unknown platform(s) {unknown}.")

        tags = p.get("hashtags") or []
        if "instagram" in platforms:
            if not p.get("instagram_caption", "").strip():
                errors.append(f"{tag}: Instagram is selected but instagram_caption is empty.")
            if not HASHTAGS_MIN <= len(tags) <= HASHTAGS_MAX:
                errors.append(f"{tag}: use {HASHTAGS_MIN}-{HASHTAGS_MAX} hashtags; got {len(tags)}.")
            bad_tags = [t for t in tags if not _HASHTAG.match(t)]
            if bad_tags:
                errors.append(f"{tag}: hashtags must be '#Word' with no spaces or punctuation: {bad_tags}.")
            full = instagram_text(p)
            if len(full) > INSTAGRAM_CAPTION_MAX:
                errors.append(
                    f"{tag}: Instagram caption plus hashtags is {len(full)} characters; "
                    f"the limit is {INSTAGRAM_CAPTION_MAX}. Shorten it."
                )
            opening = " ".join(p["instagram_caption"].lower().split()[:5])
            if opening in openings:
                errors.append(f"{tag}: opens the same way as Day {openings[opening]} ('{opening}…'). Vary it.")
            openings.setdefault(opening, p.get("day"))

        if "facebook" in platforms:
            if not p.get("facebook_post", "").strip():
                errors.append(f"{tag}: Facebook is selected but facebook_post is empty.")
            elif len(p["facebook_post"]) > FACEBOOK_MAX:
                errors.append(f"{tag}: Facebook post is over {FACEBOOK_MAX} characters.")

        if "google_business" in platforms:
            if not p.get("google_business_post", "").strip():
                errors.append(f"{tag}: Google Business is selected but google_business_post is empty.")
            elif len(p["google_business_post"]) > GOOGLE_BUSINESS_MAX:
                errors.append(
                    f"{tag}: Google Business post is {len(p['google_business_post'])} characters; "
                    f"the limit is {GOOGLE_BUSINESS_MAX}."
                )

        for problem in creative_errors(p, profile=profile):
            errors.append(f"{tag}: {problem}")
        copy = " ".join([p.get("instagram_caption", ""), p.get("facebook_post", ""),
                         p.get("google_business_post", ""), image_text(p)])
        for problem in _banned(copy):
            errors.append(f"{tag}: remove {problem}.")
        invented = unverified_figures(copy, supplied)
        if invented:
            errors.append(
                f"{tag}: uses figures the customer never gave: {sorted(set(invented))}. "
                "Only use prices, percentages and amounts the customer supplied — never estimate them."
            )

    return errors
