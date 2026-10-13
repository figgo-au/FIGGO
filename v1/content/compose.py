"""New post: one post the owner writes (or has the AI write) and places themselves, published
to the accounts they pick, from one screen.

Everything else in the product is planned -- a campaign, the written-for-you fortnight, a
flash offer. This is the owner saying "post this, there, now (or at 6pm Friday)":

    where    Instagram, Facebook, Google Business Profile -- whichever this business can
             post to (publishing.targets says which, and through which account)
    as       a post (one photo, or a carousel of up to 10), a Story, or a Reel -- made from
             the photos (media/reels.py, with the AI director if they want it), or their own
             finished video, uploaded as it is
    words    one caption, optionally different for Facebook and Google; "Write it for me"
             drafts them from a line or two (`write`)
    picture  their own photos as they are (lighting corrected only), with an optional
             headline set on the first; no photo and a headline makes a brand graphic
    when     now, a time, or saved as a draft that waits for approval like any other post

The posts live in one campaign per business, "Your own posts" (source "own"), so the
calendar, the post list, analytics and the scheduler treat them like every other post. The
calendar's one-post-per-platform-per-day rule doesn't apply to them (campaigns/slots.py):
the owner chose the day.

Their photos are kept per draft, in an upload bucket named own-<business>-<token>, so they
never mix with a campaign's listing photos and one business can't reach another's.
"""

from __future__ import annotations

import io
import json
import logging
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from PIL import Image, ImageOps

import brand
import config
from campaigns import rules
from core import clock
from media import compositor, enhance, reels, uploads, video
from media import rules as media_rules
from store import new_id

log = logging.getLogger(__name__)

SOURCE = "own"
FORMATS = ("post", "story", "reel")
PLATFORMS = ("instagram", "facebook", "google_business")
MAX_PHOTOS = 10
MIN_LEAD = timedelta(minutes=1)


class ComposeError(Exception):
    """Something the owner needs to fix; the message says what."""


# --- the campaign that holds them ----------------------------------------------------------

def campaign_id_for(business_id: str) -> str:
    safe = "".join(c for c in business_id if c.isalnum() or c in "-_")
    return f"own_{safe}"[:80]


def ensure_campaign(store, business_id: str) -> dict:
    cid = campaign_id_for(business_id)
    existing = store.get_campaign(cid)
    if existing:
        return existing
    campaign = {"id": cid, "business_id": business_id, "campaign_type": "own_posts", "title": "Your own posts",
                "goal": "Posts the owner wrote and placed themselves.", "summary": "", "prompt": "",
                "created_at": clock.iso(clock.now_utc()), "post_ids": [], "source": SOURCE}
    store.save_campaign(campaign, [])
    return {**campaign, "posts": []}


# --- photos ---------------------------------------------------------------------------------

def new_bucket(business_id: str) -> str:
    safe = "".join(c for c in business_id if c.isalnum() or c in "-_")
    return f"{reels.OWN_BUCKET}{safe}-{uuid.uuid4().hex[:8]}"


def save_photo(business_id: str, bucket: str | None, filename: str, content_type: str, blob: bytes) -> tuple[str, dict]:
    """Keep one photo for a draft. Returns (bucket, photo); a new draft gets a new bucket."""
    if not bucket or not reels.own_bucket_ok(bucket, business_id):
        bucket = new_bucket(business_id)
    photo = uploads.save_photo(bucket, filename, content_type, blob)
    return bucket, photo


def public_photo(bucket: str, photo: dict) -> dict:
    return {"id": photo["id"], "bucket": bucket, "url": reels.photo_url(bucket, photo["id"]),
            "low_res": photo.get("low_res", False), "filename": photo.get("filename", "")}


def _photos(business_id: str, bucket: str, ids: list[str]) -> list[dict]:
    if not ids:
        return []
    if not reels.own_bucket_ok(bucket, business_id):
        raise ComposeError("Those photos belong to another draft. Add them again.")
    found = []
    for pid in dict.fromkeys(ids):
        p = uploads.get_photo(bucket, pid)
        if not p or not Path(p["path"]).exists():
            raise ComposeError("A photo is missing. Remove it and add it again.")
        found.append(p)
    if len(found) > MAX_PHOTOS:
        raise ComposeError(f"Up to {MAX_PHOTOS} photos in one post.")
    return found


# --- a finished video ------------------------------------------------------------------------

def video_dir_for(bucket: str) -> Path:
    safe = "".join(c for c in bucket if c.isalnum() or c in "-_")
    return config.MEDIA_DIR / "compose_videos" / safe


def register_video(bucket: str, raw: Path) -> dict:
    """A finished video the owner just uploaded for a draft (already streamed to `raw` inside
    the draft's folder): checked it's a video of a usable length, given an id and a still
    for the post's picture. Processed for the platforms only once the post is made."""
    try:
        info = video.stream_info(raw)
        video.check_length(info["duration"])
    except ValueError as exc:
        raw.unlink(missing_ok=True)
        raise ComposeError(str(exc)) from exc
    vid = f"video_{uuid.uuid4().hex[:10]}"
    path = raw.with_name(f"{vid}{raw.suffix}")
    raw.replace(path)
    try:
        poster = video.frame_at(path, min(0.5, info["duration"] / 2), path.with_suffix(".jpg"), hdr=info["hdr"])
    except ValueError as exc:
        path.unlink(missing_ok=True)
        raise ComposeError(str(exc)) from exc
    meta = {"id": vid, "bucket": bucket, "path": str(path), "poster": str(poster),
            "duration": round(info["duration"], 1), "width": info["width"], "height": info["height"],
            "hdr": info["hdr"], "has_audio": info["has_audio"],
            "vertical": info["width"] / max(1, info["height"]) <= video.VERTICAL}
    path.with_suffix(".json").write_text(json.dumps(meta), encoding="utf-8")
    return meta


def _video(business_id: str, bucket: str, vid: str) -> dict:
    if not reels.own_bucket_ok(bucket, business_id) or not vid.replace("_", "").isalnum():
        raise ComposeError("That video belongs to another draft. Upload it again.")
    meta_path = video_dir_for(bucket) / f"{vid}.json"
    if not meta_path.exists():
        raise ComposeError("That video is missing. Upload it again.")
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    if not Path(meta["path"]).exists():
        raise ComposeError("That video is missing. Upload it again.")
    return meta


def remove_video(business_id: str, bucket: str, vid: str) -> bool:
    try:
        meta = _video(business_id, bucket, vid)
    except ComposeError:
        return False
    for key in ("path", "poster"):
        Path(meta[key]).unlink(missing_ok=True)
    (video_dir_for(bucket) / f"{vid}.json").unlink(missing_ok=True)
    return True


def public_video(meta: dict) -> dict:
    return {k: meta[k] for k in ("id", "bucket", "duration", "width", "height", "hdr", "has_audio", "vertical")}


def _plain(path: str) -> Image.Image:
    """A photo as the post's 4:5 picture: upright, lighting corrected, nothing else changed."""
    with Image.open(path) as raw:
        im = ImageOps.exif_transpose(raw).convert("RGB")
    if config.PHOTO_ENHANCE:
        im = enhance.lighting(im)
    framed, _ = media_rules.normalize(im)
    return framed


def _save_jpeg(img: Image.Image, name: str) -> str:
    config.MEDIA_DIR.mkdir(parents=True, exist_ok=True)
    path = config.MEDIA_DIR / f"{name}.jpg"
    img.save(path, "JPEG", quality=91, optimize=True)
    return str(path)


# --- the post ------------------------------------------------------------------------------

def _hashtags(raw: list[str]) -> list[str]:
    out = []
    for t in raw:
        t = t.strip()
        if t:
            out.append(t if t.startswith("#") else f"#{t}")
    return list(dict.fromkeys(out))


def _when(kind: str, date_s: str, time_s: str, tz: ZoneInfo, now: datetime) -> datetime:
    if kind == "now":
        return now
    try:
        local = datetime.combine(datetime.fromisoformat(date_s).date(),
                                 datetime.strptime(time_s, "%H:%M").time(), tz)
    except (TypeError, ValueError) as exc:
        raise ComposeError("Pick a date and a time.") from exc
    if local.astimezone(timezone.utc) < now + MIN_LEAD:
        raise ComposeError("That time has passed. Pick one at least a minute from now, or post it now.")
    if local.astimezone(timezone.utc) > now + timedelta(days=366):
        raise ComposeError("Pick a time within the next year.")
    return local.astimezone(timezone.utc)


def create(store, business_id: str, profile: dict, req: dict) -> dict:
    """Make the post from the New post form (see routers/compose.py for the fields). Returns
    the stored post; with when == "now" and nothing to wait for, already published."""
    platforms = [p for p in PLATFORMS if p in (req.get("platforms") or [])]
    if not platforms:
        raise ComposeError("Pick at least one place to post.")
    fmt = req.get("format") or "post"
    if fmt not in FORMATS:
        raise ComposeError("Post it as a post, a Story or a reel.")
    if fmt in ("story", "reel") and not any(p in ("instagram", "facebook") for p in platforms):
        raise ComposeError("Stories and reels go to Instagram and Facebook. Pick one of those, or post it as a post.")
    photos = _photos(business_id, req.get("bucket") or "", req.get("photos") or [])
    clip = _video(business_id, req.get("bucket") or "", req["video"]) if req.get("video") else None
    headline = " ".join((req.get("headline") or "").split())
    if clip:
        if photos:
            raise ComposeError("Use your photos or your video, not both.")
        if fmt == "post":
            raise ComposeError("A video goes out as a reel or a Story.")
        try:
            video.check_length(clip["duration"], story=fmt == "story")
        except ValueError as exc:
            raise ComposeError(f"{exc} Post it as a reel instead." if fmt == "story" else str(exc)) from exc
        headline = ""                      # nothing is set on a finished video
    if fmt == "reel" and not photos and not clip:
        raise ComposeError("A reel is made from your photos or your own video. Add one.")
    if not photos and not clip and not headline:
        raise ComposeError("Add a photo, or some words for the picture.")

    caption = (req.get("caption") or "").strip()
    post_id = new_id("pst")
    tz = ZoneInfo(profile.get("timezone") or "Australia/Sydney")
    now = clock.now_utc()
    when_kind = req.get("when") or "now"
    if when_kind not in ("now", "schedule", "draft"):
        raise ComposeError("Post it now, schedule it, or save it as a draft.")
    at = _when(when_kind, req.get("date") or "", req.get("time") or "", tz, now)
    image_story = fmt == "story" and len(photos) <= 1 and not clip   # several photos make a video Story
    candidate = {
        "platforms": platforms,
        "instagram_caption": caption,
        "facebook_post": (req.get("facebook_post") or "").strip() or caption,
        "google_business_post": (req.get("google_business_post") or "").strip() or caption,
        "hashtags": _hashtags(req.get("hashtags") or []),
        "image_headline": headline,
    }
    problems = rules.validate_own_post(candidate, story=fmt == "story")
    if problems:
        raise ComposeError(" ".join(problems))

    # The picture. Their photo as it is, a headline on it if they wrote one, or a brand
    # graphic of the headline when there's no photo.
    style = brand.style_for(business_id, profile)
    refs = [f"upload:{req['bucket']}:{p['id']}" for p in photos] if photos else []
    creative: dict = {"source": "customer_photo" if photos else "graphic", "format": "single", "labels": [],
                      "photo_refs": refs, "plain_photo": bool(photos) and not headline}
    if clip:
        # The video's own still is the post's picture: what Google Business gets, and what the
        # calendar shows.
        creative.update(source="customer_video", plain_photo=True)
        media_path = _save_jpeg(_plain(clip["poster"]), post_id)
    elif photos:
        first = _plain(photos[0]["path"])
        if headline:
            media_path = str(compositor.render(post={**candidate, "id": post_id, "creative": {}}, style=style,
                                               background=first, layout="photo_lower"))
        else:
            media_path = _save_jpeg(first, post_id)
        if fmt == "post" and len(photos) > 1:
            creative["format"] = "carousel"
            creative["slide_media"] = [{"path": _save_jpeg(_plain(p["path"]), f"{post_id}_s{i}"),
                                        "source": "customer_photo", "asset_id": None}
                                       for i, p in enumerate(photos[1:], start=1)]
    else:
        media_path = str(compositor.render(post={**candidate, "id": post_id, "creative": {}}, style=style,
                                           layout="graphic_statement"))
    if image_story:
        creative["publish_as"] = "story"

    campaign = ensure_campaign(store, business_id)
    posts = campaign.get("posts") or []
    approved = when_kind != "draft"
    post = {
        "id": post_id, "business_id": business_id, "campaign_id": campaign["id"],
        "day": max([p["day"] for p in posts] or [0]) + 1,
        "scheduled_at": at.isoformat(), "timezone": str(tz),
        "angle": headline or (caption.splitlines()[0][:70] if caption else {"story": "Story", "reel": "Reel"}.get(fmt, "Post")),
        **candidate,
        "image_brief": "", "rationale": "", "media_path": media_path,
        "status": "scheduled" if approved else "awaiting_approval", "attempts": 0, "results": {}, "error": None,
        "approved_at": clock.iso(now) if approved else None, "source": SOURCE, "creative": creative,
    }
    head = {k: v for k, v in campaign.items() if k != "posts"}
    head["post_ids"] = [p["id"] for p in posts] + [post_id]
    store.save_campaign(head, [post])

    if clip:
        reels.save_upload(store, store.get_post(post_id), Path(clip["path"]),
                          publish_as="story" if fmt == "story" else "reel", fit=req.get("fit") or "fill")
        Path(clip["poster"]).unlink(missing_ok=True)
        (video_dir_for(req["bucket"]) / f"{clip['id']}.json").unlink(missing_ok=True)
    elif fmt == "reel" or (fmt == "story" and not image_story):
        reels.start_reel(store, store.get_post(post_id), business_id, profile, photos=refs,
                         ai=bool(req.get("reel_ai", True)), music_id=req.get("music_id") or None,
                         publish_as="story" if fmt == "story" else "reel",
                         captions=None)
    stored = store.get_post(post_id)
    if when_kind == "now":
        import scheduler
        if not scheduler.waiting_for_video(stored):
            stored = scheduler.publish_post(post_id) or store.get_post(post_id)
    return stored


# --- "Write it for me" ---------------------------------------------------------------------

WRITE_SCHEMA = {
    "type": "object",
    "properties": {
        "instagram_caption": {"type": "string"},
        "hashtags": {"type": "array", "items": {"type": "string"}},
        "facebook_post": {"type": "string"},
        "google_business_post": {"type": "string"},
        "image_headline": {"type": "string"},
    },
    "required": ["instagram_caption", "hashtags", "facebook_post", "google_business_post", "image_headline"],
    "additionalProperties": False,
}

WRITE_SYSTEM = f"""You write one social media post for a business in Australia, from what the owner tells you. They will read it, change what they like, and publish it themselves.

- Use only the facts in the owner's note and the business details. Never add a number, price, percentage, date, time, address or claim that isn't there. If the note is thin, write less rather than invent.
- Match the business's brand voice exactly, including anything it says to avoid.
- instagram_caption: reads well on a phone; the useful, searchable details (suburb, what it is, the key feature) written naturally into the text; a clear next step. No hashtags in it.
- hashtags: 3 to 5, specific and local (#BalmainRealEstate beats #RealEstate), each '#Word' with no spaces.
- facebook_post: slightly fuller and more conversational, with the same facts and a clear next step.
- google_business_post: short, factual and local, one call to action, under {rules.GOOGLE_BUSINESS_MAX} characters. No hashtags.
- image_headline: 2 to 6 words for the picture, the one idea someone notices first, natural case, no full stop. No prices unless the owner gave one and it is the point.
- For a Story, keep image_headline strong: Stories show no caption.
- No promises or certainty claims (guaranteed, risk-free, won't last), no predictions of prices or growth, no testimonials or claims about results for other people.
- If a platform isn't selected, return an empty string for it."""


def write(note: str, *, platforms: list[str], fmt: str, profile: dict) -> dict:
    """Draft the words for a post from the owner's note. Every figure must come from the note
    or the business details; one retry with the problems, then the problems are reported."""
    from business.profile import profile_text
    from core import claude
    note = (note or "").strip()
    if len(note) < 3:
        raise ComposeError("Write a line or two about what you want to post first.")
    business = profile_text(profile)
    source = f"{note}\n{business}"
    ask = (f"<owner_note>\n{note}\n</owner_note>\n\n<business>\n{business}\n</business>\n\n"
           f"Platforms: {', '.join(platforms) or 'instagram'}. It goes out as a {fmt}.")
    messages = ask
    last: list[str] = []
    for _ in range(2):
        try:
            found, usage = claude.structured(system=WRITE_SYSTEM, content=messages, schema=WRITE_SCHEMA,
                                             model=config.ASSISTANT_MODEL, effort="low", max_tokens=3000)
        except Exception as exc:
            log.warning("write-for-me failed: %s", exc)
            raise ComposeError("The AI couldn't write this just now. Try again, or write it yourself.") from exc
        draft = {
            "platforms": platforms,
            "instagram_caption": (found.get("instagram_caption") or "").strip() if "instagram" in platforms else "",
            "facebook_post": (found.get("facebook_post") or "").strip() if "facebook" in platforms else "",
            "google_business_post": (found.get("google_business_post") or "").strip() if "google_business" in platforms else "",
            "hashtags": _hashtags(found.get("hashtags") or [])[:5] if "instagram" in platforms else [],
            "image_headline": " ".join((found.get("image_headline") or "").split()).rstrip("."),
        }
        last = rules.validate_own_post(draft, source_text=source, story=fmt == "story")
        log.info("write-for-me: $%.4f, problems %s", usage.cost_usd(config.ASSISTANT_MODEL), last)
        if not last:
            return draft
        messages = (f"{ask}\n\nYour last draft had these problems. Fix them and keep everything else:\n- "
                    + "\n- ".join(last) + f"\n\nLast draft:\n{json.dumps(draft, ensure_ascii=False)}")
    raise ComposeError("The AI's draft didn't pass our checks: " + " ".join(last))


# --- where it can go -----------------------------------------------------------------------

def targets(business_id: str) -> dict:
    """Where this business's posts go, per platform: through its own linked account, the
    shared CareTide account, or nowhere yet -- and whether anything is really posted."""
    from publishing import get_publisher_for
    publisher = get_publisher_for(business_id)
    live = bool(getattr(publisher, "live", False))
    own = {}
    if live:
        from crm import connections
        from crm.repo import for_business
        try:
            own = connections.live_accounts(for_business(business_id))
        except Exception:     # the CRM tables unavailable shouldn't hide the shared account
            own = {}
    accounts = {}
    if live and hasattr(publisher, "accounts"):
        try:
            accounts = publisher.accounts()
        except Exception as exc:
            log.warning("couldn't read the publisher's accounts: %s", exc)
    names = {"instagram": "instagram", "facebook": "facebook", "google_business": "googlebusiness"}
    out = []
    for p in PLATFORMS:
        acc = accounts.get(names[p]) if live else None
        if not live:
            out.append({"platform": p, "available": True, "handle": None, "via": "test"})
        elif acc:
            out.append({"platform": p, "available": True, "handle": acc.get("username") or acc.get("displayName"),
                        "via": "yours" if names[p] in own else "shared"})
        else:
            out.append({"platform": p, "available": False, "handle": None, "via": None})
    return {"live": live, "targets": out}
