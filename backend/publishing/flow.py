"""Publishing an approved post (prototype M6): the one place that decides what is sent where.

    1. Check every chosen platform is one of THIS business's linked accounts
       (connections.accounts_for), before anything changes.
    2. Claim the post (posts.claim): one conditional UPDATE, so of two clicks one publishes.
    3. For each platform not yet published: send it with its own key, figgo-<post>-<platform>,
       so a repeat after a timeout can't post twice; record the result.
    4. Combine the results: published, partial (some failed) or failed. While a platform is
       still processing at the provider, the post stays "publishing" (checked again later).

Ported from the old branch's scheduler.publish_post (claim, skip what already published,
one key per platform, the rollup), without its calendar or the shared-account fallback.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

import connections
import posts
from publishing import get_publisher
from publishing.base import FAILED, PROCESSING, PUBLISHED, Media, Result

log = logging.getLogger(__name__)

PLATFORMS = ("instagram", "facebook")
MAX_ATTEMPTS = 5
CHECK_EVERY = timedelta(seconds=10)   # how often a post still processing is asked about
STALE = timedelta(minutes=10)         # a post "publishing" this long, with nothing to ask about, was cut off
NAMES = {"instagram": "Instagram", "facebook": "Facebook"}


class Refused(Exception):
    """The post can't be published as asked. The message is for the owner; `status` is the
    HTTP status to answer with."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


def publish(business_id: str, post_id: str, platforms: list[str] | None) -> dict:
    """Publish the business's approved post to `platforms`, or (with None) retry the
    platforms that haven't published yet. Returns the post as the browser sees it. Raises
    Refused, or publishing.PublisherUnavailable."""
    post = posts.get(business_id, post_id)
    if post is None:
        raise Refused(404, "That post doesn't exist, or isn't yours.")
    earlier = {p["platform"]: p for p in posts.publications(business_id, [post_id])[post_id]}
    chosen = _chosen(post, earlier, platforms)
    linked = connections.accounts_for(business_id)
    for platform in chosen:
        if platform not in linked:
            raise Refused(409, f"Link {NAMES[platform]} first, in Settings > Connections.")
    if post["attempts"] >= MAX_ATTEMPTS and post["status"] in (posts.PARTIAL, posts.FAILED):
        raise Refused(409, f"This post didn't publish after {MAX_ATTEMPTS} tries. Contact FIGGO and we'll look into it.")
    publisher = get_publisher()
    claimed = posts.claim(business_id, post_id)
    if claimed is None:
        raise Refused(409, _why_not(business_id, post_id))

    results: dict[str, str] = {p: earlier[p]["status"] for p in earlier}
    try:
        for platform in chosen:
            account_id = linked[platform]["zernio_account_id"]
            before = earlier.get(platform) or {}
            got = _send(publisher, platform, account_id, claimed, before.get("media_url"))
            row = {"zernio_account_id": account_id, "zernio_post_id": got.external_id,
                   "status": got.status, "platform_post_url": got.url, "last_error": got.error,
                   "media_url": got.media_url or before.get("media_url"),
                   "media_uploaded_at": before.get("media_uploaded_at")}
            if got.status == PUBLISHED:
                row["published_at"] = datetime.now(timezone.utc)
            posts.save_publication(business_id, post_id, platform, row)
            results[platform] = got.status
    finally:
        # Whatever happened above, the post never stays claimed without a reason: a platform
        # still processing keeps it "publishing" (checked again later); otherwise it lands.
        outcome = overall(results)
        if outcome != posts.PUBLISHING:
            posts.finish(business_id, post_id, outcome)
    return _shown(business_id, post_id)


def refresh(business_id: str, post: dict) -> dict:
    """Bring a post that is publishing up to date, and return it. A platform still
    processing at the provider is asked again (at most every CHECK_EVERY); once none is,
    the post lands as published, partial or failed. A post left publishing for STALE with
    nothing to ask about was cut off mid-publish (the server stopped): it lands too, so the
    owner can retry, and the same keys make a retry safe if a platform did go out."""
    if post["status"] != posts.PUBLISHING:
        return post
    now = datetime.now(timezone.utc)
    rows = posts.publications(business_id, [post["id"]])[post["id"]]
    waiting = [r for r in rows if r["status"] == PROCESSING and r.get("zernio_post_id")]
    if waiting:
        due = [r for r in waiting if not r.get("updated_at") or now - r["updated_at"] >= CHECK_EVERY]
        if not due:
            return post
        publisher = get_publisher()
        for r in due:
            got = publisher.refresh(platform=r["platform"], external_id=r["zernio_post_id"])
            changes = {"status": got.status, "platform_post_url": got.url or r.get("platform_post_url"),
                       "last_error": got.error}
            if got.status == PUBLISHED:
                changes["published_at"] = now
            posts.save_publication(business_id, post["id"], r["platform"], {**_kept(r), **changes})
        rows = posts.publications(business_id, [post["id"]])[post["id"]]
    elif post.get("updated_at") and now - post["updated_at"] < STALE:
        return post                       # another request is publishing it right now
    outcome = overall({r["platform"]: r["status"] for r in rows})
    if outcome == posts.PUBLISHING:
        return post
    return posts.finish(business_id, post["id"], outcome) or posts.get(business_id, post["id"])


def _kept(row: dict) -> dict:
    """A publication's columns as stored, to write it back with a few changed."""
    return {k: row.get(k) for k in ("zernio_account_id", "zernio_post_id", "status", "platform_post_url",
                                    "media_url", "media_uploaded_at", "last_error", "published_at")}


def overall(results: dict[str, str]) -> str:
    """One status for the post from its platforms' (old branch's _overall, plus partial)."""
    statuses = list(results.values())
    if not statuses:
        return posts.FAILED
    if any(s in (PROCESSING, posts.P_PENDING) for s in statuses):
        return posts.PUBLISHING
    if all(s == PUBLISHED for s in statuses):
        return posts.PUBLISHED
    return posts.PARTIAL if any(s == PUBLISHED for s in statuses) else posts.FAILED


def _chosen(post: dict, earlier: dict[str, dict], platforms: list[str] | None) -> list[str]:
    """The platforms to send to now: those asked for on a first publish, or on a retry
    every platform not yet published (asked-for platforms are added to them)."""
    asked = list(dict.fromkeys(platforms or []))
    unknown = [p for p in asked if p not in PLATFORMS]
    if unknown:
        raise Refused(422, f"We can't publish to {', '.join(unknown)}.")
    if post["status"] == posts.DRAFT:
        raise Refused(409, "Approve the post first.")
    retry = [p for p, row in earlier.items() if row["status"] != PUBLISHED]
    chosen = list(dict.fromkeys(retry + [p for p in asked if earlier.get(p, {}).get("status") != PUBLISHED]))
    if not chosen:
        if post["status"] == posts.PUBLISHED:
            raise Refused(409, "This post is already published.")
        raise Refused(422, "Choose where to publish it: Instagram, Facebook or both.")
    return chosen


def _send(publisher, platform: str, account_id: str, post: dict, media_url: str | None) -> Result:
    """One platform's publish. Anything unexpected is that platform's failure, never the
    whole request's: the other platform still goes, and the post still lands."""
    try:
        return publisher.publish(platform=platform, account_id=account_id, caption=post["caption"],
                                 media=Media(path=post["media_path"], type=post["media_type"]),
                                 key=f"figgo-{post['id']}-{platform}", media_url=media_url)
    except Exception:
        log.exception("publishing post %s to %s crashed", post["id"], platform)
        return Result(status=FAILED, error=f"Something went wrong publishing to {NAMES[platform]}. "
                                           "Try again in a minute.", retryable=True)


def _why_not(business_id: str, post_id: str) -> str:
    """Why the claim found nothing to claim, read after the fact."""
    now = posts.get(business_id, post_id)
    status = now["status"] if now else None
    if status == posts.PUBLISHING:
        return "This post is already publishing."
    if status == posts.PUBLISHED:
        return "This post is already published."
    if status == posts.DRAFT:
        return "Approve the post first."
    return "This post can't be published right now. Please try again."


def _shown(business_id: str, post_id: str) -> dict:
    post = posts.get(business_id, post_id)
    return posts.shown(post, posts.publications(business_id, [post_id])[post_id])
