"""One post's numbers on one platform, turned into what we can honestly show.

Zernio reports 0 where it doesn't know yet (checked 24 Oct 2026: a post three days old was
all zeros while marked "synced"), and 0 for numbers that don't apply to the kind of post
(reel watch time on a photo). The ticket forbids showing unknown as zero, so:

- Inside the platform's reporting delay, a post is "counting": no numbers are shown.
- After it, a 0 is a real 0, shown with the time Zernio last updated it.
- Only numbers that apply to the platform are kept. "Impressions" is dropped: Instagram
  replaced it with "views", and Zernio copies one into the other (equal on every post). On
  Facebook it is the other way round: Zernio's "views" is always 0 and the real views come
  as "impressions", so that is what Facebook's views are read from (ZERNIO_FIELD).
- A value that isn't a whole, non-negative number is unknown (None), never 0.

Each post also says where it was made: "figgo" (through FIGGO) or "elsewhere" (straight on
the platform, by hand), so the dashboard can show the two apart (Kalam, 29 Oct).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

# How long each platform may take to report a new post's numbers (Zernio's own notes:
# Instagram up to 48 hours, Facebook up to 24). Until then a post is "counting".
REPORTING_DELAY = {"instagram": timedelta(hours=48), "facebook": timedelta(hours=24)}

# The numbers we show, per platform. Instagram posts have no link clicks; Facebook posts
# have no saves.
METRICS = {
    "instagram": ("views", "reach", "likes", "comments", "shares", "saves"),
    "facebook": ("views", "reach", "likes", "comments", "shares", "clicks"),
}

PLATFORMS = tuple(METRICS)

# Where Zernio puts a number when its field name isn't ours. Facebook posts: "views" is 0 on
# every post, and the real views arrive as "impressions" (checked 1 Nov on the 3 settled FIGGO
# Page posts: their impressions, 16 + 10 + 7, add up to exactly the Page's views, 33).
ZERNIO_FIELD = {"facebook": {"views": "impressions"}}

ORIGINS = ("figgo", "elsewhere")


def origin_of(item: dict) -> str:
    """Where a post was made. Zernio gives a post it published a "latePostId" (its own post
    record; checked 29 Oct: all 15 live-app posts have one that opens the same post, the 2
    made by hand on Facebook have none). "isExternal" can't tell them apart: it is true on
    every post. Only FIGGO publishes through our Zernio account, so made through Zernio means
    made through FIGGO. Later this becomes "in FIGGO's own published-post records", once
    publishing keeps them."""
    return "figgo" if item.get("latePostId") else "elsewhere"


@dataclass(frozen=True)
class PostPerformance:
    post_id: str
    platform: str
    account_id: str
    published_at: datetime | None
    url: str | None
    media_type: str | None
    state: str                                  # "counting" or "ready"
    origin: str                                 # "figgo" or "elsewhere"
    metrics: dict[str, int | None] = field(default_factory=dict)
    last_updated: datetime | None = None
    caption: str | None = None                  # the start of the post's text, to recognise it
    thumbnail: str | None = None                # the post's picture (https only), to recognise it


def _https(value) -> str | None:
    return value if isinstance(value, str) and value.startswith("https://") else None


def picture_of(item: dict) -> str | None:
    """The post's picture, so the owner can see which post it is (Kalam, 9 Nov). Zernio's
    "thumbnailUrl", else the first media item's thumbnail, else that item's own address if it
    is a picture (a video's address can't be shown as one). The address comes from outside, so
    only https is kept. Platform links expire after 2-3 days (checked 9 Nov): the page shows a
    plain tile when a picture won't load."""
    found = _https(item.get("thumbnailUrl"))
    if found:
        return found
    media = item.get("mediaItems")
    first = media[0] if isinstance(media, list) and media and isinstance(media[0], dict) else {}
    return _https(first.get("thumbnail")) or (_https(first.get("url")) if first.get("type") == "image" else None)


CAPTION_LENGTH = 100


def short_caption(value) -> str | None:
    """The first 100 characters of a post's text, on one line: enough for the owner to tell
    posts apart, without keeping whole captions."""
    if not isinstance(value, str):
        return None
    text = " ".join(value.split())
    if not text:
        return None
    return text if len(text) <= CAPTION_LENGTH else text[:CAPTION_LENGTH - 1].rstrip() + "…"


def parse_time(value) -> datetime | None:
    """Zernio's ISO times ("2026-10-21T23:02:23.000Z"); anything unreadable is None."""
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _count(value) -> int | None:
    # bool is an int in Python; True is not "1 like".
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if value < 0 or value != int(value):
        return None
    return int(value)


def from_zernio(item: dict, platform: str, account_ids: set[str], now: datetime) -> list[PostPerformance]:
    """The post's numbers on `platform`, from a Zernio analytics reply (a list item, which
    carries "platforms", or a single-post reply, which carries "platformAnalytics").

    Only entries for the business's own accounts (`account_ids`) are kept: anything from
    another account is dropped, so one business can never see another's numbers.
    """
    if platform not in METRICS:
        raise ValueError(f"unknown platform {platform!r}")
    entries = item.get("platformAnalytics") or item.get("platforms") or []
    published_at = parse_time(item.get("publishedAt"))
    out = []
    for entry in entries:
        if not isinstance(entry, dict) or entry.get("platform") != platform:
            continue
        if entry.get("accountId") not in account_ids:
            continue
        if entry.get("status") not in (None, "published"):
            continue                               # not live on the platform: nothing to count
        raw = entry.get("analytics") if isinstance(entry.get("analytics"), dict) else {}
        counting = published_at is not None and now - published_at < REPORTING_DELAY[platform]
        fields = ZERNIO_FIELD.get(platform, {})
        metrics = {} if counting else {name: _count(raw.get(fields.get(name, name))) for name in METRICS[platform]}
        out.append(PostPerformance(
            post_id=str(item.get("postId") or item.get("_id") or ""),
            platform=platform,
            account_id=entry["accountId"],
            published_at=published_at,
            url=entry.get("platformPostUrl") or item.get("platformPostUrl"),
            media_type=item.get("mediaType"),
            state="counting" if counting else "ready",
            origin=origin_of(item),
            metrics=metrics,
            last_updated=parse_time(raw.get("lastUpdated")),
            caption=short_caption(item.get("content")),
            thumbnail=picture_of(item),
        ))
    return out
