"""The campaign agent's tools.

A tool exists only for something the model can't do alone: fetch facts, check work against
fixed rules, or save. Writing is the model's job, so there is no "write caption" or
"generate hashtags" tool — that would just be Claude calling Claude with extra latency. The
image model will join this list as `generate_image` in the next phase, because Claude can't
make images.

Two ways to write, on purpose: save_campaign is a full rewrite -- it deletes every post in
the draft and mints new ones, and refuses outright the moment any post has been approved.
That's right for "make it 5 days instead of 7", wrong for "I don't like the Tuesday post" --
which would rewrite six unrelated posts to change one, and stop working entirely the moment
the customer had approved anything. edit_post is the scalpel: same post id, same day, same
schedule, every other day untouched, still allowed after other days are approved.

Tool order is fixed so the request prefix stays byte-identical and cacheable.
"""

from __future__ import annotations

import html
from dataclasses import dataclass, field
from datetime import date, datetime, time, timezone
from zoneinfo import ZoneInfo

from PIL import UnidentifiedImageError, Image as PILImage

from business.profile import get_profile, profile_text
from campaigns import rules, slots
from campaigns.playbooks import CAMPAIGN_TYPES, REQUIRES_REAL_PHOTO
from contracts import PLATFORMS, CampaignSource
from core.claude import ToolReply
from media import compositor, generator, uploads
from pg_store import mark_baseline_generated
from store import get_store, new_id, utcnow


@dataclass
class ToolContext:
    """What a tool needs to know about the conversation it's running in."""
    session_id: str
    business_id: str
    source_texts: list[str] = field(default_factory=list)   # everything the customer typed
    campaign_id: str | None = None
    prompt: str = ""                                         # the first request, verbatim
    now: datetime | None = None                              # injectable for tests
    # "customer" for a real conversation, "baseline" for the auto-generated-at-signup
    # pipeline: both run through this exact same agent loop, just with a system-authored
    # brief instead of a typed one, so this is the only thing that tells them apart.
    origin: CampaignSource = "customer"
    # Reset to False at the start of every turn (agent.py). save_campaign and edit_post both
    # set it on a successful write -- it's how the caller knows a fresh campaign is worth
    # sending back, since edit_post leaves post_ids unchanged and so can't be detected by
    # diffing them the way a full resave can.
    changed_this_turn: bool = False

    def now_local(self) -> datetime:
        tz = ZoneInfo(get_profile(self.business_id)["timezone"])
        return (self.now or datetime.now(timezone.utc)).astimezone(tz)


# --- Tool definitions -----------------------------------------------------------------

_NO_INPUT = {"type": "object", "properties": {}, "additionalProperties": False}

GET_BUSINESS_PROFILE = {
    "name": "get_business_profile",
    "description": (
        "Who you are writing for: business name, location, areas served, team, contact "
        "details and brand voice. Call this before writing anything."
    ),
    "input_schema": _NO_INPUT,
}

GET_SCHEDULING_CONTEXT = {
    "name": "get_scheduling_context",
    "description": (
        "Today's date and the current local time for the business, suggested posting times "
        "per platform, and every post already scheduled over the next two weeks. Call this "
        "before choosing dates and times — the campaign starts today, and every post must be "
        "in the future."
    ),
    "input_schema": _NO_INPUT,
}

_POST_SCHEMA = {
    "type": "object",
    "properties": {
        "day": {"type": "integer", "description": "1 for the first post, then 2, 3, ..."},
        "date": {"type": "string", "format": "date", "description": "Local date, YYYY-MM-DD. Day 1 is today."},
        "time": {"type": "string", "description": "Local time, 24-hour HH:MM."},
        "angle": {"type": "string", "description": "This post's idea in 2-5 words, e.g. 'Just listed'."},
        "platforms": {"type": "array", "items": {"type": "string", "enum": list(PLATFORMS)}},
        "instagram_caption": {"type": "string", "description": "Caption without hashtags. Empty if not posting to Instagram."},
        "facebook_post": {"type": "string", "description": "Empty if not posting to Facebook."},
        "google_business_post": {"type": "string", "description": "Empty if not posting to Google Business Profile."},
        "hashtags": {"type": "array", "items": {"type": "string"}, "description": "3-5 tags, each '#Word'."},
        "image_headline": {"type": "string", "description": "3-8 words set on the image."},
        "image_brief": {"type": "string", "description": "What the image should show."},
        "rationale": {"type": "string", "description": "One sentence: why this post, on this day."},
    },
    "required": ["day", "date", "time", "angle", "platforms", "instagram_caption", "facebook_post",
                 "google_business_post", "hashtags", "image_headline", "image_brief", "rationale"],
    "additionalProperties": False,
}

SAVE_CAMPAIGN = {
    "name": "save_campaign",
    "description": (
        "Submit the finished campaign. It is checked against platform limits and compliance "
        "rules first. If anything fails you get back the list of problems and nothing is "
        "saved — fix them all and call this again. Calling it again later in the same "
        "conversation replaces the campaign, as long as the customer hasn't approved any of it."
    ),
    # strict: the API guarantees the input matches this schema exactly, so a saved
    # campaign is always a well-formed object.
    "strict": True,
    "input_schema": {
        "type": "object",
        "properties": {
            "campaign_type": {"type": "string", "enum": CAMPAIGN_TYPES},
            "title": {"type": "string", "description": "Short internal name, e.g. '14 Cameron St launch'."},
            "goal": {"type": "string", "description": "What the campaign is for, in one sentence."},
            "summary": {"type": "string", "description": "The arc of the campaign in two or three sentences."},
            "posts": {"type": "array", "items": _POST_SCHEMA},
        },
        "required": ["campaign_type", "title", "goal", "summary", "posts"],
        "additionalProperties": False,
    },
}

EDIT_POST = {
    "name": "edit_post",
    "description": (
        "Change one post in the campaign you already saved this conversation, without "
        "touching any other day or its schedule. Use this -- never save_campaign -- when "
        "the customer points at a specific day ('change day 2', 'shorten Tuesday's caption', "
        "'I don't like the Saturday post, redo it'). Send only the fields that actually "
        "change; leave the rest null and they stay exactly as they were. Refused if that "
        "day has already been approved or published."
    ),
    "strict": True,
    "input_schema": {
        "type": "object",
        "properties": {
            "day": {"type": "integer", "description": "Which day to change -- the day number from save_campaign."},
            "instagram_caption": {"type": ["string", "null"], "description": "New caption, or null to leave unchanged."},
            "facebook_post": {"type": ["string", "null"], "description": "New Facebook post, or null to leave unchanged."},
            "google_business_post": {"type": ["string", "null"], "description": "New Google Business post, or null to leave unchanged."},
            "hashtags": {"type": ["array", "null"], "items": {"type": "string"}, "description": "New 3-5 hashtags, or null to leave unchanged."},
        },
        "required": ["day", "instagram_caption", "facebook_post", "google_business_post", "hashtags"],
        "additionalProperties": False,
    },
}

GENERATE_POST_IMAGE = {
    "name": "generate_post_image",
    "description": (
        "Generate a new background photo or graphic for one post and recompose it -- the "
        "headline, day badge and footer stay exactly as they are; only the picture behind "
        "them changes. Use this when the customer doesn't like the *photo* itself: wrong "
        "subject, wrong mood, wrong style. Not for changing the caption or the day -- "
        "edit_post and save_campaign are for that.\n\n"
        "For a post whose campaign type depicts an actual property (new_listing, "
        "price_reduction, open_home, just_sold), this is refused unless the customer has "
        "uploaded a real photo of the property -- an AI-generated image can never stand in "
        "for a specific real property, the same rule that already applies to the caption. "
        "If it's refused for that reason, tell the customer to upload one or two photos; "
        "their current image is untouched until they do."
    ),
    "strict": True,
    "input_schema": {
        "type": "object",
        "properties": {
            "day": {"type": "integer", "description": "Which day's image to regenerate."},
            "brief": {
                "type": "string",
                "description": (
                    "What the new image should show, a few words -- e.g. 'a bright modern "
                    "kitchen with morning light', 'a coffee cup on a wooden table, warm and "
                    "cosy'. Ignored when a real uploaded photo is used instead."
                ),
            },
        },
        "required": ["day", "brief"],
        "additionalProperties": False,
    },
}

# Tool order is fixed for caching (see the module docstring); every new tool is appended
# rather than interleaved so the prefix before it never moves.
TOOLS: list[dict] = [GET_BUSINESS_PROFILE, GET_SCHEDULING_CONTEXT, SAVE_CAMPAIGN, EDIT_POST,
                     GENERATE_POST_IMAGE]

# General Australian guidance, not measured for any particular account. Replace with the
# account's own engagement data once there is some.
SUGGESTED_TIMES = {
    "instagram": {"weekday": ["07:30", "12:30", "18:30"], "weekend": ["09:30", "11:00", "17:00"]},
    "facebook": {"weekday": ["09:00", "13:00", "19:00"], "weekend": ["10:00", "12:00"]},
    "google_business": {"weekday": ["09:00"], "weekend": ["09:00"]},
}


# --- Implementations -------------------------------------------------------------------

def _business_profile(ctx: ToolContext) -> ToolReply:
    return ToolReply(profile_text(get_profile(ctx.business_id)))


def slot_views(tz) -> list:
    """Every post the business has, as slots.py's PostView -- the one place that knows
    how a campaign dict (source, title) and its embedded posts map onto that module."""
    views = []
    for c in get_store().list_campaigns():
        for p in c["posts"]:
            views.append(slots.view_from_post(p, source=c.get("source") or "customer", tz=tz,
                                               campaign_name=c.get("title", "")))
    return views


def _scheduling_context(ctx: ToolContext) -> ToolReply:
    now = ctx.now_local()
    tz = now.tzinfo
    lines = [
        f"Now: {now.strftime('%A %d %B %Y, %H:%M')} ({get_profile(ctx.business_id)['timezone']})",
        f"Today (Day 1): {now.date().isoformat()}",
        "Every post time must be at least 10 minutes from now.",
        "",
        "Suggested posting times (general Australian guidance, not yet measured for this account):",
    ]
    for platform, windows in SUGGESTED_TIMES.items():
        lines.append(f"- {platform}: weekdays {', '.join(windows['weekday'])}; weekends {', '.join(windows['weekend'])}")

    lines.append("")
    lines.append(slots.scheduling_context_lines(
        slot_views(tz), today=now.date(), for_source=ctx.origin,
        ignore_campaign_id=ctx.campaign_id))
    return ToolReply("\n".join(lines))


def _save_campaign(ctx: ToolContext, args: dict) -> ToolReply:
    store = get_store()
    now = ctx.now_local()
    profile = get_profile(ctx.business_id)

    # Named rule_source, not source: ctx.source (customer/baseline) is a different concept
    # -- this is the text rules.py checks proposed figures against, not who started the turn.
    rule_source = "\n".join(ctx.source_texts) + "\n" + profile_text(profile)
    problems = rules.validate_campaign(args, now_local=now, source_text=rule_source)
    if problems:
        return ToolReply(
            "NOT SAVED. Fix every problem below, then call save_campaign again:\n"
            + "\n".join(f"- {p}" for p in problems),
            is_error=True,
        )

    # Re-saving in the same conversation replaces the draft, but never an approved one.
    existing = store.get_campaign(ctx.campaign_id) if ctx.campaign_id else None
    if existing:
        if any(p["status"] != "awaiting_approval" for p in existing["posts"]):
            return ToolReply(
                "NOT SAVED. The customer has already approved part of this campaign, so it can't "
                "be replaced. Tell them to start a new campaign instead.",
                is_error=True,
            )
    own_ids = set(existing["post_ids"]) if existing else set()
    tz = now.tzinfo
    # Snapshotted before the delete below, so a re-save of this same campaign never clashes
    # with its own old posts -- ignore_campaign_id in slots.slot_error/plan_baseline_bumps
    # below is belt-and-suspenders for that. See campaigns/slots.py's module docstring for
    # the one-post-per-platform-per-day policy this enforces.
    existing_views = [v for v in slot_views(tz) if v.id not in own_ids]

    if existing:
        store.delete_posts(existing["post_ids"])

    campaign_id = ctx.campaign_id or new_id("cmp")
    total = len(args["posts"])
    posts = []
    for raw in sorted(args["posts"], key=lambda p: p["day"]):
        local_dt = datetime.combine(date.fromisoformat(raw["date"]),
                                    time.fromisoformat(raw["time"]), tz)
        post = {
            "id": new_id("pst"),
            # Denormalised from the campaign so a tenant-scoped query on posts never has
            # to join to find its owner -- a filter you can forget is a filter that leaks.
            "business_id": ctx.business_id,
            "campaign_id": campaign_id,
            "day": raw["day"],
            "scheduled_at": local_dt.astimezone(timezone.utc).isoformat(),
            "timezone": profile["timezone"],
            "angle": raw["angle"],
            "platforms": raw["platforms"],
            "instagram_caption": raw["instagram_caption"],
            "facebook_post": raw["facebook_post"],
            "google_business_post": raw["google_business_post"],
            "hashtags": raw["hashtags"],
            "image_headline": raw["image_headline"],
            "image_brief": raw["image_brief"],
            "rationale": raw["rationale"],
            "media_path": None,
            "status": "awaiting_approval",
            "attempts": 0,
            "results": {},
            "error": None,
            "approved_at": None,
            "source": ctx.origin,
        }
        post["media_path"] = str(compositor.render(post=post, business_name=profile["name"],
                                                    total_days=total, local_dt=local_dt))
        posts.append(post)

    # One post per platform per local day, across every campaign this business has. Customer
    # campaigns beat the written-for-you baseline; see campaigns/slots.py's module docstring.
    new_views = [slots.view_from_post(p, source=ctx.origin, tz=tz) for p in posts]
    err = slots.slot_error(new_views, existing_views, new_source=ctx.origin,
                           ignore_campaign_id=campaign_id)
    if err:
        return ToolReply(f"NOT SAVED. {err}", is_error=True)

    note = ""
    if ctx.origin != "baseline":
        # A baseline post still awaiting approval is flexible: it moves or loses the
        # clashing platform rather than blocking the customer's own campaign.
        plan = slots.plan_baseline_bumps(new_views, existing_views, ignore_campaign_id=campaign_id)
        if plan.unplaced:
            return ToolReply(
                "NOT SAVED. There's no free day in the next 60 days to move a written-for-you "
                "post out of the way. Shorten the campaign.",
                is_error=True,
            )
        for m in plan.moves:
            moved = store.get_post(m.post_id)
            store.update_post(m.post_id, scheduled_at=slots.reschedule_to_day(
                moved["scheduled_at"], m.to_day, tz).isoformat())
        for d in plan.drops:
            trimmed = store.get_post(d.post_id)
            store.update_post(d.post_id,
                              platforms=[x for x in trimmed["platforms"] if x not in d.platforms])
        note = slots.summarize_bumps(plan)

    campaign = {
        "id": campaign_id,
        "business_id": ctx.business_id,
        "campaign_type": args["campaign_type"],
        # html.unescape as a defensive normalisation: the model occasionally writes a
        # business name containing "&" back out as "&amp;" in these three free-text fields
        # (never seen in the actual post captions, only here) -- harmless to unescape text
        # that was never HTML in the first place, and it stops "Harper &amp; Finch" showing
        # up verbatim in the UI.
        "title": html.unescape(args["title"]),
        "goal": html.unescape(args["goal"]),
        "summary": html.unescape(args["summary"]),
        "prompt": ctx.prompt,
        "created_at": existing["created_at"] if existing else utcnow().isoformat(),
        "post_ids": [p["id"] for p in posts],
        "source": ctx.origin,
    }
    store.save_campaign(campaign, posts)
    if ctx.origin == "baseline":
        # Set in the same call that saves the campaign, not the SSE loop that streams the
        # reply back -- a dropped connection mid-generation must not leave this unset while
        # the campaign itself is already saved (that combination is a customer stuck on an
        # empty dashboard with no way back in).
        mark_baseline_generated(ctx.business_id)
    ctx.campaign_id = campaign_id
    ctx.changed_this_turn = True

    message = (f"Saved campaign {campaign_id}: {total} posts, all awaiting the customer's approval. "
               "Nothing publishes until they approve.")
    if note:
        message += f" {note}"
    return ToolReply(message + " Now tell the customer, briefly.")


_EDITABLE_FIELDS = ("instagram_caption", "facebook_post", "google_business_post", "hashtags")


def _edit_post(ctx: ToolContext, args: dict) -> ToolReply:
    """Change one post's own copy in place: same id, same day, same schedule. The scalpel
    next to save_campaign's full rewrite -- see the module docstring on why a full resave is
    the wrong tool for a one-day change."""
    if not ctx.campaign_id:
        return ToolReply("NOT SAVED. There's no campaign in this conversation yet to edit.", is_error=True)
    campaign = get_store().get_campaign(ctx.campaign_id)
    if not campaign:
        return ToolReply("NOT SAVED. That campaign no longer exists.", is_error=True)
    post = next((p for p in campaign["posts"] if p["day"] == args["day"]), None)
    if post is None:
        return ToolReply(f"NOT SAVED. There is no day {args['day']} in this campaign.", is_error=True)
    if post["status"] not in ("awaiting_approval", "scheduled", "expired"):
        return ToolReply(
            f"NOT SAVED. Day {args['day']} is already {post['status']} and can't be changed "
            "this way. Tell the customer they can still edit it directly from the calendar "
            "if it hasn't published yet.",
            is_error=True,
        )

    fields = {k: args[k] for k in _EDITABLE_FIELDS if args.get(k) is not None}
    if not fields:
        return ToolReply("Nothing to change -- every field was left null.", is_error=True)
    candidate = {**post, **fields}

    profile = get_profile(ctx.business_id)
    # Named rule_source, not source: ctx.source (customer/baseline) is a different concept
    # -- this is the text rules.py checks proposed figures against, not who started the turn.
    rule_source = "\n".join(ctx.source_texts) + "\n" + profile_text(profile)
    problems = rules.validate_post_edit(candidate, source_text=rule_source)
    if problems:
        return ToolReply(
            f"NOT SAVED. Day {args['day']} has problems:\n" + "\n".join(f"- {p}" for p in problems),
            is_error=True,
        )

    get_store().update_post(post["id"], **fields)
    ctx.changed_this_turn = True
    return ToolReply(f"Day {args['day']} updated. Every other day in the campaign is untouched.")


def _generate_post_image(ctx: ToolContext, args: dict) -> ToolReply:
    """Replace one post's background and recompose -- the scalpel for a bad photo, the same
    way edit_post is the scalpel for bad copy. Only the background changes: the headline,
    day badge and footer are redrawn exactly as they were (see media/compositor.py), and
    nothing about the post's schedule, platforms or captions is touched."""
    if not ctx.campaign_id:
        return ToolReply("NOT GENERATED. There's no campaign in this conversation yet.", is_error=True)
    campaign = get_store().get_campaign(ctx.campaign_id)
    if not campaign:
        return ToolReply("NOT GENERATED. That campaign no longer exists.", is_error=True)
    post = next((p for p in campaign["posts"] if p["day"] == args["day"]), None)
    if post is None:
        return ToolReply(f"NOT GENERATED. There is no day {args['day']} in this campaign.", is_error=True)
    if post["status"] not in ("awaiting_approval", "scheduled", "expired"):
        return ToolReply(
            f"NOT GENERATED. Day {args['day']} is already {post['status']} -- its image can't "
            "be changed this way.",
            is_error=True,
        )

    profile = get_profile(ctx.business_id)
    local_dt = datetime.fromisoformat(post["scheduled_at"]).astimezone(ZoneInfo(profile["timezone"]))

    if campaign["campaign_type"] in REQUIRES_REAL_PHOTO:
        photos = uploads.list_photos(campaign["id"])
        if not photos:
            return ToolReply(
                f"NOT GENERATED. Day {args['day']} is a {campaign['campaign_type']} post, which "
                "has to use a real photo of the property, not an AI image. Ask the customer to "
                "upload one or two photos of the property -- their current image stays as it is "
                "until they do.",
                is_error=True,
            )
        try:
            background = PILImage.open(photos[0]["path"])
        except (OSError, UnidentifiedImageError) as exc:
            return ToolReply(f"NOT GENERATED. Couldn't open the uploaded photo: {exc}", is_error=True)
    else:
        try:
            background = generator.generate_background(args["brief"])
        except generator.GenerationError as exc:
            return ToolReply(f"NOT GENERATED. The image model failed: {exc}", is_error=True)
        if background is None:
            return ToolReply(
                "NOT GENERATED. Image generation isn't turned on for this account yet. Tell "
                "the customer their current image stays as it is for now.",
                is_error=True,
            )

    path = compositor.render(post=post, business_name=profile["name"],
                             total_days=len(campaign["posts"]), local_dt=local_dt,
                             background=background)
    get_store().update_post(post["id"], media_path=str(path))
    ctx.changed_this_turn = True
    return ToolReply(f"Day {args['day']}'s image has been regenerated. Nothing else about the post changed.")


def dispatch(name: str, args: dict, ctx: ToolContext) -> ToolReply:
    if name == "get_business_profile":
        return _business_profile(ctx)
    if name == "get_scheduling_context":
        return _scheduling_context(ctx)
    if name == "save_campaign":
        return _save_campaign(ctx, args)
    if name == "edit_post":
        return _edit_post(ctx, args)
    if name == "generate_post_image":
        return _generate_post_image(ctx, args)
    return ToolReply(f"Unknown tool {name!r}.", is_error=True)
