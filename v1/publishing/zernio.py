"""Live publishing through Zernio, which posts via its own approved Meta app, so we skip
Meta's app review for now.

Built from Kalam's tested flow (Kerb Publishing Plan, 22 Sep 2026) and Zernio's docs:

    POST /v1/media/presign  {filename, contentType, size}  -> uploadUrl, publicUrl
    PUT  <uploadUrl>        raw bytes, matching Content-Type  -> 200
    POST /v1/posts          content + mediaItems + platforms + publishNow  -> "processing"
    GET  /v1/posts/{id}     -> status + platformPostUrl

Decisions carried over from his note, each of which matters:
- Always `publishNow`, never `scheduledFor`. Zernio keeps uploaded media in /temp/ for 7
  days, and a monthly calendar would outlive it. Our scheduler holds the calendar and
  uploads seconds before publishing, so the media only has to survive seconds.
- A 409 carrying `details.existingPostId` is SUCCESS. Their documented idempotency doesn't
  behave as documented: a retry is caught by content-hash dedup and returns 409, not the
  original post. Treating that as failure would mark live posts failed.
- Error mapping lives in `map_error` and nowhere else. Only some errors carry a stable
  code, so part of it has to match on message text, and that breaks silently if they
  reword something. One place to fix.
- `accountId` goes in as a string and comes back as an object, so parse defensively.
"""

from __future__ import annotations

import logging
from pathlib import Path

import httpx

import config
from publishing.base import Publisher, PublishResult

log = logging.getLogger(__name__)

# Our platform names -> Zernio's. Instagram is verified live; the others are only used if
# an account with that exact platform string is connected, otherwise they're skipped.
PLATFORM_NAMES = {"instagram": "instagram", "facebook": "facebook", "google_business": "googlebusiness"}


class ZernioError(Exception):
    def __init__(self, message: str, retryable: bool, status_code: int | None = None, body=None):
        super().__init__(message)
        self.retryable = retryable
        self.status_code = status_code
        self.body = body


def map_error(status_code: int, body) -> tuple[str, bool]:
    """(message fit to show a customer, retryable?) for a Zernio error response.

    The ONLY place that interprets Zernio error text.
    """
    msg = ""
    code = None
    if isinstance(body, dict):
        err = body.get("error")
        msg = body.get("message") or (err.get("message") if isinstance(err, dict) else err) or ""
        code = body.get("code") or (err.get("code") if isinstance(err, dict) else None)
    msg = str(msg or body or f"HTTP {status_code}")

    if code == "INSTAGRAM_CAPTION_TOO_LONG":
        return "Instagram caption is over 2,200 characters.", False
    if status_code == 401:
        return "Zernio rejected the API key.", False
    if status_code == 403 or "do not belong to this user" in msg.lower():
        return "That social account isn't connected to this Zernio profile.", False
    if "image not found" in msg.lower():
        return "Zernio couldn't fetch the image (upload may have failed).", True
    if status_code == 429:
        return "Rate limited by Zernio; will retry.", True
    if status_code >= 500:
        return f"Zernio server error ({status_code}); will retry.", True
    return msg, False


STORY_PLATFORMS = ("instagram", "facebook")
STORY_MAX_SECONDS = 60          # a video Story, on both (Instagram Reels run to 90)
FACEBOOK_REEL_MAX_SECONDS = 60  # longer than this goes out as an ordinary Facebook video


def video_placement(zplatform: str, video: dict, thumbnail: str | None = None) -> dict | None:
    """platformSpecificData for a video. Instagram: a Story, or a Reel also shown in the feed.
    Facebook: a Story, a Reel (3-60 s), or with neither set an ordinary video post -- what
    a longer clip becomes, since a Facebook Reel can't run past 60 seconds."""
    as_story = video.get("publish_as") == "story"
    if zplatform == "instagram":
        if as_story:
            return {"contentType": "story"}
        return {"shareToFeed": True, **({"instagramThumbnail": thumbnail} if thumbnail else {})}
    if zplatform == "facebook":
        if as_story:
            return {"contentType": "story"}
        if (video.get("duration") or 0) <= FACEBOOK_REEL_MAX_SECONDS:
            return {"contentType": "reel"}
    return None


def _story_too_long(zplatform: str, video: dict | None) -> str | None:
    if (video and video.get("publish_as") == "story" and zplatform in STORY_PLATFORMS
            and (video.get("duration") or 0) > STORY_MAX_SECONDS):
        return (f"A Story can be up to {STORY_MAX_SECONDS} seconds and this video is "
                f"{video['duration']:.0f}. Post it as a reel, or make it shorter.")
    return None


def _find_post_id(data) -> str | None:
    if not isinstance(data, dict):
        return None
    for holder in (data.get("post"), data):
        if isinstance(holder, dict):
            for key in ("_id", "id", "postId"):
                if holder.get(key):
                    return str(holder[key])
    return None


def _find(data, key: str):
    """First value for `key` anywhere in a nested response."""
    if isinstance(data, dict):
        if data.get(key):
            return data[key]
        for v in data.values():
            found = _find(v, key)
            if found:
                return found
    elif isinstance(data, list):
        for v in data:
            found = _find(v, key)
            if found:
                return found
    return None


class ZernioPublisher(Publisher):
    name = "zernio"
    live = True

    def __init__(self, api_key: str | None = None, base_url: str | None = None,
                 http: httpx.Client | None = None) -> None:
        self.api_key = api_key or config.ZERNIO_API_KEY
        if not self.api_key:
            raise ZernioError("ZERNIO_API_KEY is not set.", retryable=False)
        self.base = (base_url or config.ZERNIO_BASE_URL).rstrip("/")
        self.http = http or httpx.Client(timeout=30.0)
        self._accounts: dict[str, dict] | None = None

    # --- plumbing ------------------------------------------------------------------

    def _call(self, method: str, path: str, **kw) -> dict:
        headers = {"Authorization": f"Bearer {self.api_key}", **kw.pop("headers", {})}
        try:
            r = self.http.request(method, f"{self.base}{path}", headers=headers, **kw)
        except httpx.HTTPError as exc:
            raise ZernioError(f"Couldn't reach Zernio: {exc}", retryable=True) from exc
        try:
            body = r.json()
        except ValueError:
            body = r.text
        if r.status_code >= 400:
            message, retryable = map_error(r.status_code, body)
            raise ZernioError(message, retryable, r.status_code, body)
        return body if isinstance(body, dict) else {"raw": body}

    def scoped(self, accounts: dict[str, dict]) -> "ZernioPublisher":
        """The same publisher, posting only to one business's own linked accounts
        (crm/connections.live_accounts), instead of the process-wide account lookup."""
        other = ZernioPublisher(self.api_key, self.base, self.http)
        other._accounts = dict(accounts)
        return other

    def accounts(self) -> dict[str, dict]:
        """Connected accounts, keyed by Zernio platform name. Cached for the process."""
        if self._accounts is None:
            data = self._call("GET", "/v1/accounts")
            found: dict[str, dict] = {}
            want_ig = config.ZERNIO_INSTAGRAM_USERNAME.lstrip("@").lower()
            for acc in data.get("accounts", []):
                if acc.get("isActive") is False:
                    continue
                platform = acc.get("platform")
                if platform == "instagram" and config.ZERNIO_INSTAGRAM_ACCOUNT_ID:
                    if acc.get("_id") != config.ZERNIO_INSTAGRAM_ACCOUNT_ID:
                        continue
                elif platform == "instagram" and want_ig and (acc.get("username") or "").lower() != want_ig:
                    continue
                found.setdefault(platform, acc)
            self._accounts = found
            log.info("zernio accounts: %s", {p: a.get("username") for p, a in found.items()})
        return self._accounts

    # --- Publisher -----------------------------------------------------------------

    def describe(self) -> str:
        try:
            accs = self.accounts()
        except ZernioError as exc:
            return f"LIVE (Zernio) — account lookup failed: {exc}"
        names = ", ".join(f"{p} @{a.get('username')}" for p, a in accs.items()) or "no connected accounts"
        return f"LIVE (Zernio) — posts really go out to: {names}"

    def supports(self, platform: str) -> bool:
        return PLATFORM_NAMES.get(platform) in self.accounts()

    def _upload(self, media_path: Path) -> str:
        """Presign and upload one image; its public URL."""
        data = Path(media_path).read_bytes()
        presign = self._call("POST", "/v1/media/presign", json={
            "filename": Path(media_path).name, "contentType": "image/jpeg", "size": len(data)})
        put = self.http.put(presign["uploadUrl"], content=data, headers={"Content-Type": "image/jpeg"})
        if put.status_code >= 400:
            raise ZernioError(f"Image upload failed (HTTP {put.status_code}).", retryable=True)
        return presign["publicUrl"]

    def _upload_as(self, path: Path, content_type: str) -> str:
        """Presign and upload one file of any type (video/mp4 for reels); its public URL."""
        data = Path(path).read_bytes()
        presign = self._call("POST", "/v1/media/presign", json={
            "filename": Path(path).name, "contentType": content_type, "size": len(data)})
        put = self.http.put(presign["uploadUrl"], content=data, headers={"Content-Type": content_type})
        if put.status_code >= 400:
            raise ZernioError(f"Upload failed (HTTP {put.status_code}).", retryable=True)
        return presign["publicUrl"]

    def publish(self, *, platform: str, text: str, media_path: Path, idempotency_key: str,
                extra_media: tuple[Path, ...] = (), video: dict | None = None,
                story: bool = False) -> PublishResult:
        zplatform = PLATFORM_NAMES[platform]
        account = self.accounts().get(zplatform)
        if not account:
            return PublishResult(status="skipped", error=f"No {platform} account connected in Zernio.")
        too_long = _story_too_long(zplatform, video)
        if too_long:
            return PublishResult(status="failed", error=too_long)
        try:
            target: dict = {"platform": zplatform, "accountId": str(account["_id"])}
            if video:
                # One 9:16 H.264 video: a Reel or a Story on Instagram and on Facebook
                # (docs.zernio.com/platforms/instagram, /facebook).
                url = self._upload_as(Path(video["path"]), "video/mp4")
                item: dict = {"url": url, "type": "video"}
                if video.get("poster") and Path(video["poster"]).exists():
                    item["thumbnail"] = self._upload_as(Path(video["poster"]), "image/jpeg")
                placement = video_placement(zplatform, video, item.get("thumbnail"))
                if placement:
                    target["platformSpecificData"] = placement
                media_items = [item]
            elif story and zplatform in STORY_PLATFORMS:
                # One 9:16 picture (media/story.py). Stories show no caption.
                media_items = [{"url": self._upload(media_path), "type": "image"}]
                target["platformSpecificData"] = {"contentType": "story"}
            else:
                # A carousel is the same call with more mediaItems: Instagram takes up to 10, all
                # shown at the first one's shape -- every slide here is the same 4:5 as the
                # cover. Facebook takes up to 10 as an album (scheduler.py decides when).
                # Google Business takes the cover only.
                extra = extra_media[:9] if zplatform in ("instagram", "facebook") else ()
                urls = [self._upload(media_path)] + [self._upload(x) for x in extra]
                media_items = [{"url": u, "type": "image"} for u in urls]
            body = {
                "content": text,
                "publishNow": True,
                "platforms": [target],
                "mediaItems": media_items,
            }
            try:
                resp = self._call("POST", "/v1/posts", json=body, headers={"x-request-id": idempotency_key})
            except ZernioError as exc:
                existing = _find(exc.body, "existingPostId") if exc.status_code == 409 else None
                if existing:
                    # Already published (or publishing) — a retry, not a failure.
                    log.info("zernio 409 dedup -> treating as success: %s", existing)
                    return self.refresh(platform=platform, external_id=str(existing))
                raise

            post_id = _find_post_id(resp)
            if not post_id:
                return PublishResult(status="failed", error=f"Zernio returned no post id: {resp}")
            status = self._status(resp)
            return PublishResult(status=status, external_id=post_id, url=_find(resp, "platformPostUrl"))
        except ZernioError as exc:
            log.warning("zernio publish failed (%s): %s", "retryable" if exc.retryable else "final", exc)
            return PublishResult(status="failed", error=str(exc), retryable=exc.retryable)

    def refresh(self, *, platform: str, external_id: str) -> PublishResult:
        try:
            resp = self._call("GET", f"/v1/posts/{external_id}")
        except ZernioError as exc:
            return PublishResult(status="processing", external_id=external_id, error=str(exc),
                                 retryable=exc.retryable)
        return PublishResult(status=self._status(resp), external_id=external_id,
                             url=_find(resp, "platformPostUrl"),
                             error=_find(resp, "errorMessage") or None)

    @staticmethod
    def _status(resp: dict) -> str:
        raw = str(_find(resp, "status") or "").lower()
        if raw == "published":
            return "published"
        if raw in ("failed", "error"):
            return "failed"
        return "processing"   # processing | publishing | scheduled | partial -> check again later
