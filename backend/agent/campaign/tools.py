"""The campaign planner's tools.

    ask_owner       show the owner a card of questions (choices, dates, short answers, a
                    photo to add, listings to pick) instead of asking in plain text. It ends
                    the turn: the owner's answers are their next message.
    save_campaign   save the whole plan: the days, and for each post its format, places,
                    listings, caption and the prompt for its picture or reel. Replaces the
                    plan saved before.
    change_post     replace one post of the saved plan, leaving the rest.

What the planner knows (the business, its About section, the chosen places and listings,
today's date, the saved plan) is in its instructions (chat.py), so it never spends a step
looking it up.

Checked in code before anything is saved, whatever the model intends:
    - places are among the ones the owner chose; listings among the ones they allowed;
      photos among those added in this chat
    - days, times, dates and reel timings make sense
    - at most 5 hashtags a post (Instagram's limit since Dec 2025)
    - prices and discounts are only the owner's own figures (rules.py)
    - no claims FIGGO can't check (rules.claims_in)
    - an offer is the owner's, confirmed by them as real
Nothing is made, charged or posted here.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from agent import credits, rules
from agent.campaign import store
from agent.tools import Tool, ToolContext, ToolRefused

PLATFORMS = ("instagram", "facebook")
FORMATS = ("picture", "reel")
SHAPES = ("4:5", "1:1", "9:16")
QUESTION_KINDS = ("choice", "choices", "text", "date", "photo", "listings")

MAX_DAYS = 21
MAX_POSTS = 30
MAX_HASHTAGS = 5                       # Instagram's limit since Dec 2025
REEL_SECONDS = (5, 60)                 # what a plan may ask for; FIGGO's video tool makes up
                                       # to 10 s per clip today, longer reels are joined later
CAPTION_MAX = 2200                     # Instagram's limit

_TIME = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")
_HASHTAG = re.compile(r"^#[^\s#]{1,60}$")
# A price or a discount: $25, $19.95, 20%, 20 per cent, 15 off.
_MONEY = re.compile(r"\$\s?\d[\d,]*(?:\.\d+)?|\d[\d,]*(?:\.\d+)?\s?(?:%|per ?cent\b|percent\b|off\b)",
                    re.I)


@dataclass(frozen=True)
class CampaignContext(ToolContext):
    """What the campaign tools know, set by the server, never by the model."""
    platforms: tuple[str, ...] = ()
    listings: dict = field(default_factory=dict)     # id -> the listing's facts (allowed ones)
    photo_ids: tuple[str, ...] = ()                  # photos added in this chat
    today: date | None = None                        # Sydney
    facts: str = ""                                  # listing and business words, for figures


# --- Checks -------------------------------------------------------------------------------

def _text(value, name: str, max_length: int, *, required: bool = False) -> str:
    text = (value or "").strip() if isinstance(value, str) else ""
    if required and not text:
        raise ToolRefused(f"{name} is empty")
    if len(text) > max_length:
        raise ToolRefused(f"{name} is too long (at most {max_length} characters)")
    return text


def _money_not_given(text: str, given: str) -> list[str]:
    """Prices and discounts in `text` whose figure the owner didn't give."""
    known = {f for f in rules._figures(given)}
    missing = []
    for found in _MONEY.findall(text or ""):
        for figure in rules._figures(found):
            if figure not in known and found.strip() not in missing:
                missing.append(found.strip())
    return missing


def _check_words(texts: list[str], given: str) -> None:
    claims = sorted({c for t in texts for c in rules.claims_in(t)})
    if claims:
        raise ToolRefused(f"FIGGO can't make claims it can't check ({', '.join(claims)}). "
                          "Leave them out, or reword them as the owner's plain facts")
    invented = [m for t in texts for m in _money_not_given(t, given)]
    if invented:
        raise ToolRefused(f"these prices or discounts aren't the owner's ({', '.join(dict.fromkeys(invented))}). "
                          "Use only figures the owner gave (in this chat or in a listing), or ask them")


def _date(value, name: str) -> date:
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        raise ToolRefused(f"{name} must be a date like 2026-12-15") from None


def _hashtags(values) -> list[str]:
    tags = []
    for raw in values or []:
        tag = "#" + str(raw).strip().lstrip("#").replace(" ", "")
        if not _HASHTAG.match(tag):
            raise ToolRefused(f"{raw!r} isn't a hashtag")
        if tag.lower() not in (t.lower() for t in tags):
            tags.append(tag)
    if len(tags) > MAX_HASHTAGS:
        raise ToolRefused(f"at most {MAX_HASHTAGS} hashtags a post (Instagram's limit)")
    return tags


def _reel(raw, post_name: str) -> dict:
    if not isinstance(raw, dict):
        raise ToolRefused(f"{post_name} is a reel: give its reel (seconds, beats, sound)")
    seconds = raw.get("seconds")
    if not isinstance(seconds, int) or not REEL_SECONDS[0] <= seconds <= REEL_SECONDS[1]:
        raise ToolRefused(f"{post_name}: a reel is {REEL_SECONDS[0]} to {REEL_SECONDS[1]} seconds")
    beats = []
    last_end = 0.0
    for n, beat in enumerate(raw.get("beats") or [], start=1):
        try:
            start, end = float(beat["start"]), float(beat["end"])
        except (KeyError, TypeError, ValueError):
            raise ToolRefused(f"{post_name}, beat {n}: give its start and end in seconds") from None
        if not (0 <= start < end <= seconds) or start < last_end - 0.01:
            raise ToolRefused(f"{post_name}, beat {n}: the beats must run in order within the "
                              f"reel's {seconds} seconds")
        last_end = end
        beats.append({"start": start, "end": end,
                      "shows": _text(beat.get("shows"), f"{post_name}, beat {n}", 400, required=True),
                      "on_screen_text": _text(beat.get("on_screen_text"), f"{post_name}, beat {n} text", 80)})
    if not 2 <= len(beats) <= 10:
        raise ToolRefused(f"{post_name}: a reel has 2 to 10 beats")
    return {"seconds": seconds, "beats": beats, "sound": _text(raw.get("sound"), f"{post_name} sound", 200)}


def _post(raw: dict, n: int, days: int, ctx: CampaignContext) -> dict:
    name = f"post {n}"
    day = raw.get("day")
    if not isinstance(day, int) or not 1 <= day <= days:
        raise ToolRefused(f"{name}: its day must be 1 to {days}")
    time = _text(raw.get("time"), f"{name} time", 5, required=True)
    if not _TIME.match(time):
        raise ToolRefused(f"{name}: the time is written like 18:30")
    fmt = raw.get("format")
    if fmt not in FORMATS:
        raise ToolRefused(f"{name}: format is picture or reel")
    places = list(dict.fromkeys(raw.get("platforms") or []))
    if not places:
        raise ToolRefused(f"{name}: say where it's posted")
    wrong = [p for p in places if p not in ctx.platforms]
    if wrong:
        raise ToolRefused(f"{name}: the owner didn't choose {', '.join(wrong)} for this campaign. "
                          f"Use only: {', '.join(ctx.platforms)}")
    listing_ids = list(dict.fromkeys(raw.get("listing_ids") or []))
    unknown = [i for i in listing_ids if i not in ctx.listings]
    if unknown:
        raise ToolRefused(f"{name}: {', '.join(unknown)} isn't one of the listings the owner chose")
    photo_ids = list(dict.fromkeys(raw.get("photo_ids") or []))
    if [i for i in photo_ids if i not in ctx.photo_ids]:
        raise ToolRefused(f"{name}: use only photos the owner added in this chat")
    shape = raw.get("aspect_ratio") or ("9:16" if fmt == "reel" else "4:5")
    if shape not in SHAPES:
        raise ToolRefused(f"{name}: the shape is one of {', '.join(SHAPES)}")
    reel = _reel(raw.get("reel"), name) if fmt == "reel" else None
    return {
        "day": day, "time": time, "format": fmt, "platforms": places,
        "listing_ids": listing_ids, "photo_ids": photo_ids, "aspect_ratio": shape,
        "purpose": _text(raw.get("purpose"), f"{name} purpose", 80, required=True),
        "headline": _text(raw.get("headline"), f"{name} headline", 60),
        "caption": _text(raw.get("caption"), f"{name} caption", CAPTION_MAX, required=True),
        "hashtags": _hashtags(raw.get("hashtags")),
        "call_to_action": _text(raw.get("call_to_action"), f"{name} call to action", 100),
        "visual": _text(raw.get("visual"), f"{name} visual", 1500, required=True),
        "reel": reel,
    }


def _post_words(post: dict) -> list[str]:
    words = [post["headline"], post["caption"], post["call_to_action"]]
    if post["reel"]:
        words += [b["on_screen_text"] for b in post["reel"]["beats"]]
    return words


def _given(ctx: CampaignContext) -> str:
    return " ".join([ctx.owner_words, ctx.facts])


def _numbered(posts: list[dict], start: date) -> list[dict]:
    posts = sorted(posts, key=lambda p: (p["day"], p["time"]))
    for n, post in enumerate(posts, start=1):
        post["id"] = f"p{n}"
        post["date"] = (start + timedelta(days=post["day"] - 1)).isoformat()
    return posts


def summary(plan: dict) -> dict:
    """The plan in numbers, for the owner's card and the model."""
    posts = plan.get("posts") or []
    reels = [p for p in posts if p["format"] == "reel"]
    start = date.fromisoformat(plan["start_date"])
    return {
        "title": plan.get("title"), "days": plan["days"], "start_date": plan["start_date"],
        "end_date": (start + timedelta(days=plan["days"] - 1)).isoformat(),
        "posts": len(posts), "pictures": len(posts) - len(reels), "reels": len(reels),
        "reel_seconds": sum(p["reel"]["seconds"] for p in reels),
        "platforms": sorted({pl for p in posts for pl in p["platforms"]}),
    }


def credits_needed(plan: dict) -> dict:
    need = credits.needed([("video" if p["format"] == "reel" else "image",
                            p["reel"]["seconds"] if p["reel"] else None) for p in plan["posts"]])
    return {"pictures": need[credits.IMAGE], "reel_seconds": need[credits.VIDEO]}


def check_plan(arguments: dict, ctx: CampaignContext) -> dict:
    """The model's plan, checked and tidied. Raises ToolRefused saying what to fix."""
    if not ctx.platforms:
        raise ToolRefused("the owner hasn't chosen anywhere to post: ask them to tick Instagram "
                          "or Facebook above the message box")
    today = ctx.today or date.today()
    start = _date(arguments.get("start_date"), "start_date")
    if start < today:
        raise ToolRefused(f"start_date {start} is in the past (today is {today})")
    if start > today + timedelta(days=365):
        raise ToolRefused("start_date is more than a year away")
    days = arguments.get("days")
    if not isinstance(days, int) or not 1 <= days <= MAX_DAYS:
        raise ToolRefused(f"a campaign runs 1 to {MAX_DAYS} days")
    raw_posts = arguments.get("posts") or []
    if not 1 <= len(raw_posts) <= MAX_POSTS:
        raise ToolRefused(f"a campaign has 1 to {MAX_POSTS} posts")
    posts = [_post(p, n, days, ctx) for n, p in enumerate(raw_posts, start=1)]

    offer = arguments.get("offer")
    words = [w for p in posts for w in _post_words(p)]
    if offer:
        text = _text(offer.get("text"), "the offer", 120, required=True)
        if not offer.get("owner_confirmed_real"):
            raise ToolRefused("ask the owner to confirm the offer is real (and that any 'was' "
                              "price is one they really charged) before saving it")
        ends = offer.get("ends")
        ends = _date(ends, "the offer's end").isoformat() if ends else None
        offer = {"text": text, "ends": ends}
        words.append(text)
    _check_words(words, _given(ctx))

    look = arguments.get("look") or {}
    plan = {
        "title": _text(arguments.get("title"), "title", 80, required=True),
        "goal": _text(arguments.get("goal"), "goal", 200, required=True),
        "occasion": _text(arguments.get("occasion"), "occasion", 80),
        "look": {"style": _text(look.get("style"), "look.style", 400, required=True),
                 "colours": [_text(c, "a colour", 40) for c in (look.get("colours") or [])][:5],
                 "mood": [_text(m, "a mood word", 30) for m in (look.get("mood") or [])][:6]},
        "start_date": start.isoformat(), "days": days,
        "why": _text(arguments.get("why"), "why", 600, required=True),
        "offer": offer,
        "posts": _numbered(posts, start),
    }
    return plan


def _saved_answer(ctx: CampaignContext, plan: dict) -> dict:
    left = credits.summary(ctx.business_id)
    return {
        "saved": True,
        "summary": summary(plan),
        "credits_needed": credits_needed(plan),
        "credits_left_this_month": {k: v["left"] for k, v in left.items()
                                    if k in ("pictures", "reel_seconds")},
        "next": ("Saved. The owner sees the whole plan, day by day, as a card. Nothing is made, "
                 "charged or posted yet. Reply in 2 to 4 short lines: the shape and why, then "
                 "ask what they'd like to change. Don't list the posts again."),
    }


# --- The tools ----------------------------------------------------------------------------

def save_campaign(ctx: CampaignContext, arguments: dict) -> dict:
    plan = check_plan(arguments, ctx)
    store.save_plan(ctx.business_id, ctx.session_id, plan)
    return _saved_answer(ctx, plan)


def change_post(ctx: CampaignContext, arguments: dict) -> dict:
    campaign = store.get(ctx.business_id, ctx.session_id)
    plan = (campaign or {}).get("plan")
    if not plan:
        raise ToolRefused("there's no saved plan yet: use save_campaign")
    number = arguments.get("number")
    if not isinstance(number, int) or not 1 <= number <= len(plan["posts"]):
        raise ToolRefused(f"number must be 1 to {len(plan['posts'])}")
    post = _post(arguments.get("post") or {}, number, plan["days"], ctx)
    words = _post_words(post) + ([plan["offer"]["text"]] if plan.get("offer") else [])
    _check_words(words, _given(ctx))
    posts = [p for i, p in enumerate(plan["posts"], start=1) if i != number] + [post]
    plan = {**plan, "posts": _numbered(posts, date.fromisoformat(plan["start_date"]))}
    store.save_plan(ctx.business_id, ctx.session_id, plan)
    return _saved_answer(ctx, plan)


def ask_owner(ctx: CampaignContext, arguments: dict) -> dict:
    """Checks the card; the conversation (chat.py) shows it. Ends the turn."""
    check_questions(arguments)
    return {"shown": True,
            "next": "The owner sees the questions as a card and answers in their next message."}


def check_questions(arguments: dict) -> dict:
    questions = arguments.get("questions") or []
    if not 1 <= len(questions) <= 4:
        raise ToolRefused("ask 1 to 4 questions at a time")
    seen = set()
    for n, q in enumerate(questions, start=1):
        qid = _text(q.get("id"), f"question {n} id", 40, required=True)
        if qid in seen:
            raise ToolRefused(f"two questions have the id {qid!r}")
        seen.add(qid)
        _text(q.get("question"), f"question {n}", 200, required=True)
        kind = q.get("kind")
        if kind not in QUESTION_KINDS:
            raise ToolRefused(f"question {n}: kind is one of {', '.join(QUESTION_KINDS)}")
        options = q.get("options") or []
        if kind in ("choice", "choices") and not 2 <= len(options) <= 6:
            raise ToolRefused(f"question {n}: give 2 to 6 options")
        for o in options:
            _text(o.get("label"), f"question {n}, an option", 60, required=True)
            _text(o.get("detail"), f"question {n}, an option's detail", 120)
    _text(arguments.get("intro"), "intro", 200)
    return arguments


# --- Schemas (OpenAI strict: every property required; optional ones may be null) --------

_REEL = {
    "type": ["object", "null"],
    "description": "For a reel: its length and its beats, in order. null for a picture.",
    "properties": {
        "seconds": {"type": "integer", "description": "5 to 60. Pick from the playbook for the reel's job."},
        "beats": {
            "type": "array",
            "description": "2 to 10 moments in order. The first is the hook (0 to 1-3 s).",
            "items": {
                "type": "object",
                "properties": {
                    "start": {"type": "number", "description": "Seconds from the start."},
                    "end": {"type": "number"},
                    "shows": {"type": "string", "description": "What the viewer sees: subject, camera move, light. A prompt for the video model."},
                    "on_screen_text": {"type": "string", "description": "Words on screen, short; empty for none."},
                },
                "required": ["start", "end", "shows", "on_screen_text"],
                "additionalProperties": False,
            },
        },
        "sound": {"type": "string", "description": "The sound's mood and pace (no song names)."},
    },
    "required": ["seconds", "beats", "sound"],
    "additionalProperties": False,
}

_POST = {
    "type": "object",
    "properties": {
        "day": {"type": "integer", "description": "1 is the start date."},
        "time": {"type": "string", "description": "Local time to post, 24-hour HH:MM."},
        "format": {"type": "string", "enum": list(FORMATS)},
        "platforms": {"type": "array", "items": {"type": "string", "enum": list(PLATFORMS)},
                      "description": "Only places the owner chose."},
        "listing_ids": {"type": "array", "items": {"type": "string"},
                        "description": "The listings this post shows (their ids). Empty for a post about the business itself."},
        "photo_ids": {"type": "array", "items": {"type": "string"},
                      "description": "Photos the owner added in this chat to build it from. Usually empty."},
        "aspect_ratio": {"type": "string", "enum": list(SHAPES),
                         "description": "4:5 for feed pictures, 9:16 for reels, 1:1 when it must be square."},
        "purpose": {"type": "string", "description": "This post's one job, in a few words: 'Tease', 'The reveal', 'Last chance'."},
        "headline": {"type": "string", "description": "The few words on the picture or the reel's cover. Empty for none."},
        "caption": {"type": "string", "description": "The caption: hook first, short paragraphs, call to action last. No hashtags here."},
        "hashtags": {"type": "array", "items": {"type": "string"}, "description": "3 to 5, specific."},
        "call_to_action": {"type": "string", "description": "What the viewer should do."},
        "visual": {"type": "string", "description": (
            "For a picture: the full prompt for the image model: the real listing (built from its "
            "photos), setting, composition, light, the campaign's colours and mood, where the "
            "headline sits. For a reel: its overall look. Never invented people, reviews or features.")},
        "reel": _REEL,
    },
    "required": ["day", "time", "format", "platforms", "listing_ids", "photo_ids", "aspect_ratio",
                 "purpose", "headline", "caption", "hashtags", "call_to_action", "visual", "reel"],
    "additionalProperties": False,
}

_PLAN = {
    "type": "object",
    "properties": {
        "title": {"type": "string", "description": "A short name for the campaign."},
        "goal": {"type": "string", "description": "What it's for, in one line."},
        "occasion": {"type": "string", "description": "The occasion, or empty."},
        "look": {
            "type": "object",
            "properties": {
                "style": {"type": "string", "description": "The look and feel for every post: light, colours, mood, type."},
                "colours": {"type": "array", "items": {"type": "string"}},
                "mood": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["style", "colours", "mood"],
            "additionalProperties": False,
        },
        "start_date": {"type": "string", "description": "YYYY-MM-DD, today or later."},
        "days": {"type": "integer", "description": f"1 to {MAX_DAYS}."},
        "why": {"type": "string", "description": "Why this length, this mix and these listings, from the playbook, in 2 or 3 sentences for the owner."},
        "offer": {
            "type": ["object", "null"],
            "description": "The owner's offer, if the campaign has one; else null.",
            "properties": {
                "text": {"type": "string", "description": "Exactly as the owner gave it."},
                "ends": {"type": ["string", "null"], "description": "YYYY-MM-DD, or null if the owner gave no end."},
                "owner_confirmed_real": {"type": "boolean"},
            },
            "required": ["text", "ends", "owner_confirmed_real"],
            "additionalProperties": False,
        },
        "posts": {"type": "array", "items": _POST},
    },
    "required": ["title", "goal", "occasion", "look", "start_date", "days", "why", "offer", "posts"],
    "additionalProperties": False,
}

_QUESTIONS = {
    "type": "object",
    "properties": {
        "intro": {"type": "string", "description": "One short friendly line above the questions."},
        "questions": {
            "type": "array",
            "description": "1 to 4 questions.",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string", "description": "A short id, like 'start' or 'offer'."},
                    "question": {"type": "string"},
                    "kind": {"type": "string", "enum": list(QUESTION_KINDS), "description": (
                        "choice: pick one option; choices: pick any; text: a short answer; "
                        "date: a date; photo: the owner adds a photo; listings: pick from their listings.")},
                    "options": {
                        "type": "array",
                        "description": "For choice and choices: 2 to 6 suggestions. Empty otherwise.",
                        "items": {
                            "type": "object",
                            "properties": {"label": {"type": "string"},
                                           "detail": {"type": "string", "description": "A few words more, or empty."}},
                            "required": ["label", "detail"],
                            "additionalProperties": False,
                        },
                    },
                    "allow_other": {"type": "boolean", "description": "Let the owner type their own answer too."},
                    "placeholder": {"type": "string", "description": "An example answer for text, or empty."},
                },
                "required": ["id", "question", "kind", "options", "allow_other", "placeholder"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["intro", "questions"],
    "additionalProperties": False,
}

ASK_OWNER = Tool(
    name="ask_owner",
    description=("Ask the owner what you need to know, as a card they answer with a tap: choices "
                 "with your suggestions, a date, a short answer, a photo to add, or listings to "
                 "pick. Use it for every question, never questions in plain text. The turn ends "
                 "here; their answers are their next message."),
    parameters=_QUESTIONS, run=ask_owner, status="Preparing a few questions…", ends_turn=True)

SAVE_CAMPAIGN = Tool(
    name="save_campaign",
    description=("Save the whole campaign plan: its look, start date and length, and every post "
                 "with its day, time, format, places, listings, caption, hashtags and the prompt "
                 "for its picture or reel. Replaces the plan saved before. Nothing is made, "
                 "charged or posted."),
    parameters=_PLAN, run=save_campaign, status="Planning your campaign…")

CHANGE_POST = Tool(
    name="change_post",
    description="Replace one post of the saved plan (by its number), leaving the others as they are.",
    parameters={"type": "object",
                "properties": {"number": {"type": "integer", "description": "The post's number in the saved plan, from 1."},
                               "post": _POST},
                "required": ["number", "post"], "additionalProperties": False},
    run=change_post, status="Changing that post…")

TOOLS = [ASK_OWNER, SAVE_CAMPAIGN, CHANGE_POST]


def now_sydney() -> datetime:
    return datetime.now(credits.SYDNEY)
