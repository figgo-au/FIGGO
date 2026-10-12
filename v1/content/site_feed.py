"""The business's latest posts, for its own website (the website widget's posts section).

Only posts that actually went out (status "published") are shown, newest first, with the
words that were actually published: the Instagram text (or Facebook's, if Instagram wasn't
used), in the language the owner chose for that post. Hashtags are dropped, because on a
website they are clutter rather than links. A post links to where it lives on Instagram or
Facebook only when the platform gave us that address; a dry-run "published" post has none,
and gets no invented link.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from pathlib import Path

from campaigns.rules import instagram_text
from content import translate
from media import reels
from store import get_store

MAX_POSTS = 12
TEXT_LIMIT = 280
_HASHTAG = re.compile(r"(?<!\w)#\w+")


def _published_text(post: dict) -> tuple[str, str | None]:
    """The text that went out, and the platform it went out on (Instagram preferred)."""
    results = post.get("results") or {}
    for platform, english in (("instagram", lambda: instagram_text(post)), ("facebook", lambda: post.get("facebook_post") or "")):
        if (results.get(platform) or {}).get("status") == "published":
            return translate.text_for(post, platform, english()), platform
    return translate.text_for(post, "instagram", instagram_text(post)), None


def website_text(text: str) -> str:
    """Hashtags out, whitespace tidied, cut at a word near TEXT_LIMIT characters."""
    clean = _HASHTAG.sub("", text)
    clean = "\n".join(" ".join(line.split()) for line in clean.splitlines())
    clean = re.sub(r"\n{3,}", "\n\n", clean).strip()
    if len(clean) <= TEXT_LIMIT:
        return clean
    cut = clean[:TEXT_LIMIT].rsplit(" ", 1)[0].rstrip(" ,.;:-")
    return f"{cut}…"


def _link(post: dict, platform: str | None) -> str | None:
    url = ((post.get("results") or {}).get(platform or "") or {}).get("url")
    return url if isinstance(url, str) and url.startswith("https://") else None


def image_path(post: dict) -> Path | None:
    """The picture to show: a reel's cover frame, else the post's own image."""
    video = reels.ready_video(post)
    for candidate in ((video or {}).get("poster"), post.get("media_path")):
        if candidate and Path(candidate).exists():
            return Path(candidate)
    return None


def published_posts(business_id: str) -> list[dict]:
    """This business's published posts, newest first. The store is already bound to the
    business on Postgres; the extra check covers the single-tenant JSON store."""
    posts = [p for p in get_store(business_id).posts_with_status("published") if p.get("business_id") == business_id]
    return sorted(posts, key=lambda p: p.get("scheduled_at") or "", reverse=True)


def feed(business_id: str, *, count: int, image_url: Callable[[str], str]) -> list[dict]:
    """What the website shows: one card per post. `image_url(post_id)` is where its picture is
    served: the public route for a visitor's browser, the signed-in one for the owner's preview."""
    items = []
    for post in published_posts(business_id)[: max(1, min(count, MAX_POSTS))]:
        text, platform = _published_text(post)
        img = image_path(post)
        items.append({
            "id": post["id"],
            "text": website_text(text),
            "date": post.get("scheduled_at"),
            "image": image_url(post["id"]) if img else None,
            "alt": (post.get("image_headline") or post.get("angle") or "").strip()[:120] or None,
            "is_reel": bool(reels.ready_video(post)),
            "link": _link(post, platform),
            "platform": platform,
        })
    return items


def published_post(business_id: str, post_id: str) -> dict | None:
    """One post, only if it belongs to this business and has been published."""
    post = get_store(business_id).get_post(post_id)
    if post is None or post.get("business_id") != business_id or post.get("status") != "published":
        return None
    return post
