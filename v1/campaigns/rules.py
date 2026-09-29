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


def _banned(copy: str) -> list[str]:
    low = copy.lower()
    return [f"'{phrase}' — {why}" for phrase, why in BANNED_CLAIMS.items()
            if re.search(r"(?<![a-z])" + re.escape(phrase) + r"(?![a-z])", low)]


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

    copy = " ".join([post.get("instagram_caption", ""), post.get("facebook_post", ""),
                     post.get("google_business_post", "")])
    for problem in _banned(copy):
        errors.append(f"Remove {problem}.")
    invented = unverified_figures(copy, supplied)
    if invented:
        errors.append(
            f"These figures don't appear anywhere in what you told us, so we can't post "
            f"them as fact: {', '.join(invented)}."
        )
    return errors


def schedule_conflicts(posts: list[dict], taken: dict[tuple[date, str], bool]) -> list[str]:
    """Every (date, platform) in `posts` that collides with a *fixed* slot already on the
    calendar -- another campaign's post that either wasn't ours to move (see the module
    note above `_save_campaign` in campaigns/tools.py) or has already been approved.

    `taken` maps (date, platform) -> is_fixed. A day/platform pair marked flexible (an
    unapproved baseline post) is not a conflict here at all -- the caller relocates it
    instead of refusing the new campaign, so it never reaches this check.
    """
    errors = []
    for p in posts:
        try:
            d = date.fromisoformat(p["date"])
        except (KeyError, ValueError):
            continue   # already reported by validate_campaign's own date check
        for plat in p.get("platforms") or []:
            if taken.get((d, plat)):
                errors.append(
                    f"Day {p.get('day')}: {plat} already has a post on {d} from another "
                    f"campaign. Choose a different platform for that day, or drop it."
                )
    return errors


def validate_campaign(
    campaign: dict,
    *,
    now_local: datetime,
    source_text: str,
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

        copy = " ".join([p.get("instagram_caption", ""), p.get("facebook_post", ""),
                         p.get("google_business_post", ""), p.get("image_headline", "")])
        for problem in _banned(copy):
            errors.append(f"{tag}: remove {problem}.")
        invented = unverified_figures(copy, supplied)
        if invented:
            errors.append(
                f"{tag}: uses figures the customer never gave: {sorted(set(invented))}. "
                "Only use prices, percentages and amounts the customer supplied — never estimate them."
            )

    return errors
