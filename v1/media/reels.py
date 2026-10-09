"""A post's video: a reel made from the business's photos, or a finished video they upload.

Lives on the post as creative["video"] (no migration):
    {"kind": "reel" | "upload", "status": "rendering" | "ready" | "failed",
     "path", "poster", "duration", "publish_as": "reel" | "story", "error", "photos"}

When a post has a ready video, Instagram and Facebook get the video instead of the picture
(scheduler.py); Google Business keeps the picture, since it doesn't take video posts.

Which photos a reel uses, in order: the campaign's own uploads (the customer's real
photos), then the brand kit's office/team/locality photos, then the post's own designed
image and carousel slides. Real photos first, the same rule as the picture picker.
"""

from __future__ import annotations

import logging
from pathlib import Path

import brand
import config
from media import uploads, video
from media import autogen

log = logging.getLogger(__name__)

MAX_PHOTOS = 6
# Output size and frame rate; tests shrink these so a render takes a fraction of a second.
REEL_SIZE = (video.W, video.H)
REEL_FPS = video.FPS
MAX_UPLOAD_BYTES = 250 * 1024 * 1024
UPLOAD_TYPES = {"video/mp4", "video/quicktime", "video/x-m4v", "video/webm", "video/mpeg"}


def video_dir() -> Path:
    return Path(config.MEDIA_DIR) / "video"


def info(post: dict) -> dict | None:
    return (post.get("creative") or {}).get("video")


def ready_video(post: dict) -> dict | None:
    """The post's video if it's rendered and still on disk, else None."""
    v = info(post)
    if v and v.get("status") == "ready" and v.get("path") and Path(v["path"]).exists():
        return v
    return None


def photos_for(post: dict, business_id: str) -> list[Path]:
    found: list[Path] = []
    for p in uploads.list_photos(post["campaign_id"]):
        if p.get("path") and Path(p["path"]).exists():
            found.append(Path(p["path"]))
    for a in brand.photos_of(business_id, ("locality", "office", "team")):
        if a.get("path") and Path(a["path"]).exists():
            found.append(Path(a["path"]))
    if post.get("media_path") and Path(post["media_path"]).exists():
        found.append(Path(post["media_path"]))
    for s in (post.get("creative") or {}).get("slide_media") or []:
        if s.get("path") and Path(s["path"]).exists():
            found.append(Path(s["path"]))
    seen, out = set(), []
    for p in found:
        if str(p) not in seen:
            seen.add(str(p))
            out.append(p)
    return out[:MAX_PHOTOS]


def default_captions(post: dict) -> list[str]:
    spec = post.get("creative") or {}
    out = [post.get("image_headline") or ""]
    out += [k for k in (spec.get("key_points") or []) if k]
    out += [s.get("headline", "") for s in (spec.get("slides") or []) if isinstance(s, dict)]
    return [c.strip() for c in out if c and c.strip()][:MAX_PHOTOS]


def _set(store, post_id: str, **fields) -> dict:
    post = store.get_post(post_id)
    creative = dict(post.get("creative") or {})
    creative["video"] = {**(creative.get("video") or {}), **fields}
    return store.update_post(post_id, creative=creative)


def start_reel(store, post: dict, business_id: str, profile: dict, *, captions: list[str] | None = None,
               end_line: str | None = None, publish_as: str = "reel") -> dict:
    """Start rendering a reel for `post` in the background. Returns the post as it is now."""
    photos = photos_for(post, business_id)
    if not photos:
        raise ValueError("Add a photo or two first (on the campaign or in Settings > Business), "
                         "or upload a finished video instead.")
    captions = [c.strip()[:90] for c in (captions if captions is not None else default_captions(post)) if c.strip()]
    contact = profile.get("phone") or profile.get("instagram_handle") or ""
    end_line = end_line or (f"Message us to book · {contact}" if contact else "Message us to book")
    out = video_dir() / f"{post['id']}.mp4"
    spec = video.ReelSpec(photos=photos, captions=captions, end_title=profile.get("name", ""), end_line=end_line,
                          style=brand.style_for(business_id, profile), size=REEL_SIZE, fps=REEL_FPS)
    if spec.duration > video.MAX_SECONDS:
        spec.seconds_per_photo = 2.5
    current = _set(store, post["id"], kind="reel", status="rendering", error=None, path=None, poster=None,
                   publish_as=publish_as if publish_as in ("reel", "story") else "reel",
                   photos=len(photos), captions=captions)
    autogen._background(_render, store, post["id"], spec, out, name=f"reel-{post['id']}")
    return current


def _render(store, post_id: str, spec: video.ReelSpec, out: Path) -> None:
    try:
        meta = video.render(spec, out)
        _set(store, post_id, status="ready", path=meta["path"], poster=meta["poster"], duration=meta["duration"])
    except Exception as exc:
        log.exception("reel render failed for %s", post_id)
        _set(store, post_id, status="failed", error=str(exc)[:300])


def save_upload(store, post: dict, upload_path: Path, *, publish_as: str = "reel") -> dict:
    """Process an uploaded video (already streamed to `upload_path`) in the background."""
    out = video_dir() / f"{post['id']}.mp4"
    current = _set(store, post["id"], kind="upload", status="rendering", error=None, path=None, poster=None,
                   publish_as=publish_as if publish_as in ("reel", "story") else "reel")
    autogen._background(_normalise, store, post["id"], upload_path, out, name=f"video-{post['id']}")
    return current


def _normalise(store, post_id: str, src: Path, out: Path) -> None:
    try:
        meta = video.normalise_upload(src, out)
        _set(store, post_id, status="ready", path=meta["path"], poster=meta["poster"], duration=round(meta["duration"], 1))
    except Exception as exc:
        log.warning("uploaded video rejected for %s: %s", post_id, exc)
        _set(store, post_id, status="failed", error=str(exc)[:300])
    finally:
        try:
            src.unlink(missing_ok=True)
        except OSError:
            pass


def set_publish_as(store, post_id: str, publish_as: str) -> dict:
    if publish_as not in ("reel", "story"):
        raise ValueError("publish as 'reel' or 'story'")
    return _set(store, post_id, publish_as=publish_as)


def remove(store, post: dict) -> dict:
    v = info(post)
    if v:
        for key in ("path", "poster"):
            if v.get(key):
                Path(v[key]).unlink(missing_ok=True)
    creative = dict(post.get("creative") or {})
    creative.pop("video", None)
    return store.update_post(post["id"], creative=creative)


