"""Post performance read back from the platforms (through Zernio's analytics API).

For each published post and platform, Zernio's post id is in results[platform].external_id;
GET /v1/analytics?postId=... returns impressions, reach, views, likes, comments, shares,
saves, clicks and engagement rate. We store one row per post and platform (post_metrics),
refreshed hourly by the worker and on demand from the Analytics page.

Honest numbers: a metric the platform didn't return stays NULL (shown as "—"), never 0. A
plan without analytics (HTTP 402) is recorded once and shown plainly; a post still syncing
(HTTP 202) is simply tried again later.
"""

from __future__ import annotations

import logging
from datetime import timedelta

from core import clock
from crm.repo import Conflict, Repo
from crm.tables import POST_METRICS
from integrations.zernio_api import ZernioClient, ZernioError

log = logging.getLogger(__name__)

METRICS = ("impressions", "reach", "views", "likes", "comments", "shares", "saves", "clicks")
_ALIASES = {"engagementRate": "engagement_rate", "engagement_rate": "engagement_rate", "plays": "views",
            "videoViews": "views", "video_views": "views", "linkClicks": "clicks", "link_clicks": "clicks"}


def _numbers(d: dict) -> dict:
    out = {}
    for k, v in d.items():
        key = _ALIASES.get(k, k)
        if key in METRICS or key == "engagement_rate":
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                out[key] = float(v) if key == "engagement_rate" else int(v)
    return out


def extract(payload, platform: str) -> dict:
    """The metric numbers for `platform` from an analytics response, wherever they sit: the
    response's shape for a single post isn't pinned down in Zernio's docs, so look for the
    documented metric names rather than a path."""
    best: dict = {}

    def walk(node, platform_hint: str | None = None):
        nonlocal best
        if isinstance(node, dict):
            hint = node.get("platform") or platform_hint
            found = _numbers(node)
            if found and (hint in (None, platform)) and len(found) > len(best):
                best = found
            for v in node.values():
                walk(v, hint)
        elif isinstance(node, list):
            for v in node:
                walk(v, platform_hint)

    walk(payload)
    return best


def sync_post(repo: Repo, post: dict, client: ZernioClient | None = None) -> dict:
    """Refresh one post's metrics on every platform it was published to."""
    client = client or ZernioClient()
    out = {}
    for platform, result in (post.get("results") or {}).items():
        ext = (result or {}).get("external_id")
        if (result or {}).get("status") != "published" or not ext or str(ext).startswith("dry_"):
            continue
        try:
            payload = client.post_analytics(ext)
        except ZernioError as exc:
            out[platform] = {"error": exc.message, "status": exc.status}
            if exc.status == 402:
                return {"unavailable": exc.message}
            continue
        numbers = extract(payload, "googlebusiness" if platform == "google_business" else platform)
        if not numbers:
            out[platform] = {"pending": True}
            continue
        row = {"post_id": post["id"], "platform": platform, "external_id": str(ext), "raw": payload if len(str(payload)) < 20000 else None,
               "fetched_at": clock.iso(clock.now_utc()), **{m: numbers.get(m) for m in METRICS},
               "engagement_rate": numbers.get("engagement_rate")}
        existing = repo.list(POST_METRICS, {"post_id": post["id"], "platform": platform}, limit=1)
        try:
            if existing:
                repo.update(POST_METRICS, existing[0]["id"], **{k: v for k, v in row.items() if k not in ("post_id", "platform")})
            else:
                repo.insert(POST_METRICS, row)
        except Conflict:
            pass
        out[platform] = numbers
    return out


def due_posts(store, *, days: int = 30) -> list[dict]:
    since = clock.now_utc() - timedelta(days=days)
    out = []
    for p in store.posts_with_status("published"):
        try:
            when = clock.parse(p["scheduled_at"])
        except (ValueError, TypeError):
            continue
        if when >= since and any((r or {}).get("external_id") for r in (p.get("results") or {}).values()):
            out.append(p)
    return out
