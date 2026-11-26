"""Live publishing through Zernio (prototype M6): PUBLISHER=zernio.

Ported from the old branch's v1/publishing/zernio.py (Nikhil, on Kalam's live test of 22 Sep
2026, old:v1/docs/PUBLISHING.md). For each platform, one Zernio post:

    POST /v1/media/presign  {filename, contentType, size}  -> uploadUrl, publicUrl
    PUT  <uploadUrl>        the bytes (no API key)          -> 200
    POST /v1/posts          caption + media + one platform, publishNow, Idempotency-Key
    GET  /v1/posts/{id}     while it is "processing"         -> published + its link

What that test found, and this keeps:
- A 409 carrying details.existingPostId is SUCCESS: a repeat landed there rather than on its
  key. Treating it as a failure would mark live posts failed.
- Zernio's errors don't all carry a code, so part of map_error matches message text. It is
  the one place that reads Zernio's errors: a rewording is fixed here, once.
- accountId goes in as a string and comes back as an object, so answers are read defensively.

The account is passed in by the publish flow, from the business's own linked accounts.
"""

from __future__ import annotations

import logging

import storage
import zernio
from publishing import media as media_prep
from publishing.base import FAILED, PROCESSING, PUBLISHED, Media, Publisher, Result

log = logging.getLogger(__name__)

NAMES = {"instagram": "Instagram", "facebook": "Facebook"}


def map_error(exc: zernio.ZernioError, platform: str) -> tuple[str, bool]:
    """(a sentence for the owner, worth retrying?) for a Zernio refusal. The ONLY place that
    interprets Zernio's errors."""
    name = NAMES[platform]
    code, said, status = (exc.code or "").upper(), (exc.said or "").lower(), exc.status
    if code == "INSTAGRAM_CAPTION_TOO_LONG":
        return "Instagram takes captions of up to 2,200 characters. Shorten it in a new post.", False
    if (code in ("ACCOUNT_DISCONNECTED", "ACCOUNT_RESTRICTED", "ACCOUNT_NOT_FOUND",
                 "ACCOUNT_NOT_ENABLED_FOR_POSTING") or status in (404, 422)
            or "do not belong" in said or "disconnected" in said):
        return f"{name} needs linking again. Reconnect it in Settings > Connections, then try again.", False
    if status == 402 or code == "PROFILE_OVER_LIMIT":
        return "Publishing isn't available on FIGGO's current plan just now. We've been told.", False
    if status == 401:
        return "We couldn't publish just now. We've been told, and are sorting it out.", False
    if status == 403:
        return f"{name} needs linking again. Reconnect it in Settings > Connections, then try again.", False
    if "image not found" in said or status == 429 or status >= 500 or status == 0:
        return f"We couldn't reach {name} just now. Try again in a minute.", True
    return f"{name} didn't accept the post. Check the caption and picture, then try again.", False


def placement(platform: str, media_type: str) -> dict | None:
    """platformSpecificData for a clip (the old branch's video_placement, without Stories):
    on Instagram a single video is a Reel, also shown in the feed; on Facebook it goes as an
    ordinary video, since a Facebook Reel must be 3 to 60 s and the clip's length isn't known
    yet (M5 will record it)."""
    if media_type == "video" and platform == "instagram":
        return {"shareToFeed": True}
    return None


class ZernioPublisher(Publisher):
    name = "zernio"
    live = True

    def publish(self, *, platform: str, account_id: str, caption: str, media: Media, key: str,
                media_url: str | None = None) -> Result:
        try:
            url, kind = self._upload(platform, media, key)
            target: dict = {"platform": platform, "accountId": account_id}
            special = placement(platform, media.type)
            if special:
                target["platformSpecificData"] = special
            body = {"content": caption, "publishNow": True, "platforms": [target],
                    "mediaItems": [{"url": url, "type": kind}]}
            try:
                answer = zernio.create_post(body, key)
            except zernio.ZernioError as exc:
                existing = exc.details.get("existingPostId") if exc.status == 409 else None
                if existing:
                    # Already posted (or posting): a repeat, not a failure.
                    log.info("Zernio 409 with existingPostId for %s: treated as the same post", key)
                    return self.refresh(platform=platform, external_id=str(existing))
                raise
            post_id = _post_id(answer)
            if not post_id:
                log.error("Zernio answered a post for %s without its id", key)
                return Result(status=FAILED, error=f"We couldn't confirm the post on {NAMES[platform]}. "
                                                   "Check it there before trying again.")
            return _result(answer, post_id, platform, media_url=url)
        except zernio.ZernioError as exc:
            message, retryable = map_error(exc, platform)
            log.warning("publishing %s to %s refused (%s %s): %s", key, platform, exc.status, exc.code, exc.said or exc)
            return Result(status=FAILED, error=message, retryable=retryable)
        except storage.StorageError as exc:
            log.error("reading the post's media for %s failed: %s", key, exc)
            return Result(status=FAILED, error="We couldn't read the post's picture just now. Try again in a minute.",
                          retryable=True)

    def refresh(self, *, platform: str, external_id: str) -> Result:
        try:
            answer = zernio.get_post(external_id)
        except zernio.ZernioError as exc:
            log.warning("checking Zernio post %s failed: %s", external_id, exc)
            return Result(status=PROCESSING, external_id=external_id)      # ask again later
        return _result(answer, external_id, platform)

    def _upload(self, platform: str, media: Media, key: str) -> tuple[str, str]:
        """Upload the media fresh for this attempt; (Zernio's address for it, its type)."""
        data = storage.download(media.path)
        if media.type == "video":
            content_type, kind, ext = "video/mp4", "video", "mp4"
        else:
            data, content_type, kind, ext = media_prep.for_platform(data, platform), "image/jpeg", "image", "jpg"
        upload_url, public_url = zernio.presign(f"{key}.{ext}", content_type, len(data))
        zernio.upload(upload_url, data, content_type)
        return public_url, kind


def _post_id(answer: dict) -> str | None:
    holder = answer.get("post") if isinstance(answer.get("post"), dict) else answer
    for key in ("_id", "id", "postId"):
        if holder.get(key):
            return str(holder[key])
    return None


def _result(answer: dict, post_id: str, platform: str, media_url: str | None = None) -> Result:
    """Our Result from a Zernio post (from create or read). The platform's own entry wins
    over the post's overall status; anything not yet final is still processing."""
    post = answer.get("post") if isinstance(answer.get("post"), dict) else answer
    entry = next((p for p in post.get("platforms") or [] if isinstance(p, dict) and p.get("platform") == platform), {})
    raw = str(entry.get("status") or post.get("status") or "").lower()
    url = entry.get("platformPostUrl") or post.get("platformPostUrl")
    if raw == "published":
        return Result(status=PUBLISHED, external_id=post_id, url=url, media_url=media_url)
    if raw in ("failed", "error", "cancelled"):
        reason = str(entry.get("errorMessage") or post.get("errorMessage") or "")
        category = str(entry.get("errorCategory") or "")
        log.warning("Zernio post %s failed on %s (%s): %s", post_id, platform, category, reason)
        name = NAMES[platform]
        if category in ("auth_expired", "account_issue"):
            error = f"{name} needs linking again. Reconnect it in Settings > Connections, then try again."
        elif category in ("platform_rate_limit", "platform_error", "system_error"):
            error = f"{name} couldn't take the post just now. Try again in a few minutes."
        else:
            error = f"{name} didn't accept the post. Check the caption and picture, then try again."
        return Result(status=FAILED, external_id=post_id, error=error,
                      retryable=category in ("platform_rate_limit", "platform_error", "system_error"),
                      media_url=media_url)
    return Result(status=PROCESSING, external_id=post_id, url=url, media_url=media_url)
