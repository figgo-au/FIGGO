"""The campaign agent's tools.

A tool exists only for something the model can't do alone: fetch facts, check work against
fixed rules, or save. Writing is the model's job, so there is no "write caption" or
"generate hashtags" tool — that would just be Claude calling Claude with extra latency. The
image model will join this list as `generate_image` in the next phase, because Claude can't
make images.

Tool order is fixed so the request prefix stays byte-identical and cacheable.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from business.profile import get_profile, profile_text
from campaigns import rules
from campaigns.playbooks import CAMPAIGN_TYPES
from contracts import PLATFORMS
from core.claude import ToolReply
from media import placeholder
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

TOOLS: list[dict] = [GET_BUSINESS_PROFILE, GET_SCHEDULING_CONTEXT, SAVE_CAMPAIGN]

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
    for platform, slots in SUGGESTED_TIMES.items():
        lines.append(f"- {platform}: weekdays {', '.join(slots['weekday'])}; weekends {', '.join(slots['weekend'])}")

    upcoming = []
    horizon = now + timedelta(days=14)
    for p in get_store().posts_with_status("awaiting_approval", "scheduled"):
        at = datetime.fromisoformat(p["scheduled_at"]).astimezone(tz)
        if now <= at <= horizon and p.get("campaign_id") != ctx.campaign_id:
            upcoming.append(f"- {at.strftime('%a %d %b %H:%M')}: {p['angle']} ({', '.join(p['platforms'])})")
    lines.append("")
    lines.append("Already scheduled in the next two weeks (avoid clashing on the same platform "
                 "within the same hour):")
    lines.extend(sorted(upcoming) or ["- nothing"])
    return ToolReply("\n".join(lines))


def _save_campaign(ctx: ToolContext, args: dict) -> ToolReply:
    store = get_store()
    now = ctx.now_local()
    profile = get_profile(ctx.business_id)

    source = "\n".join(ctx.source_texts) + "\n" + profile_text(profile)
    problems = rules.validate_campaign(args, now_local=now, source_text=source)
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
        store.delete_posts(existing["post_ids"])

    campaign_id = ctx.campaign_id or new_id("cmp")
    tz = now.tzinfo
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
        }
        post["media_path"] = str(placeholder.render(post=post, business_name=profile["name"],
                                                    total_days=total, local_dt=local_dt))
        posts.append(post)

    campaign = {
        "id": campaign_id,
        "business_id": ctx.business_id,
        "campaign_type": args["campaign_type"],
        "title": args["title"],
        "goal": args["goal"],
        "summary": args["summary"],
        "prompt": ctx.prompt,
        "created_at": existing["created_at"] if existing else utcnow().isoformat(),
        "post_ids": [p["id"] for p in posts],
    }
    store.save_campaign(campaign, posts)
    ctx.campaign_id = campaign_id

    return ToolReply(
        f"Saved campaign {campaign_id}: {total} posts, all awaiting the customer's approval. "
        "Nothing publishes until they approve. Now tell the customer, briefly."
    )


def dispatch(name: str, args: dict, ctx: ToolContext) -> ToolReply:
    if name == "get_business_profile":
        return _business_profile(ctx)
    if name == "get_scheduling_context":
        return _scheduling_context(ctx)
    if name == "save_campaign":
        return _save_campaign(ctx, args)
    return ToolReply(f"Unknown tool {name!r}.", is_error=True)
