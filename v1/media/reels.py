"""A post's video: a reel made from the business's photos, or a finished video they upload.

Lives on the post as creative["video"] (no migration):
    {"kind": "reel" | "upload", "status": "rendering" | "ready" | "failed",
     "path", "poster", "duration", "publish_as": "reel" | "story", "error", "photos",
     "photo_refs", "captions", "end_line", "ai": {...director summary}, "music": {"id", "name"}}

When a post has a ready video, Instagram and Facebook get the video instead of the picture
(scheduler.py); Google Business keeps the picture, since it doesn't take video posts.

The photos a reel may use (`candidates`), real photos first: the post's own photos (a post
the owner wrote on New post), the campaign's uploads (the customer's real photos), the
brand kit's office/team/locality photos, then the post's own designed image and carousel
slides -- "designed" because they carry words, so the renderer never crops them. The owner
can pick and order them; otherwise the AI director (media/reel_director.py) chooses, or the
first few are used in that order.
"""

from __future__ import annotations

import logging
from pathlib import Path

import brand
import config
from media import autogen, music, reel_director, uploads, video

log = logging.getLogger(__name__)

MAX_PHOTOS = 10            # scenes in one reel: about 30 seconds
DEFAULT_SCENES = 6         # used when nobody picked
STORY_MAX_SECONDS = 60     # Instagram and Facebook video Stories
# Output size and frame rate; tests shrink these so a render takes a fraction of a second.
REEL_SIZE = (video.W, video.H)
REEL_FPS = video.FPS
MAX_UPLOAD_BYTES = 250 * 1024 * 1024
UPLOAD_TYPES = {"video/mp4", "video/quicktime", "video/x-m4v", "video/webm", "video/mpeg", "video/3gpp"}
OWN_BUCKET = "own-"        # upload buckets of New post drafts: own-<business>-<token>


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


def own_bucket_ok(bucket: str, business_id: str) -> bool:
    safe = "".join(c for c in business_id if c.isalnum() or c in "-_")
    return bucket.startswith(f"{OWN_BUCKET}{safe}-")


def photo_url(bucket: str, photo_id: str) -> str:
    if bucket.startswith(OWN_BUCKET):
        return f"/api/compose/photos/{bucket}/{photo_id}/file"
    return f"/api/campaigns/{bucket}/photos/{photo_id}/file"


def _upload(bucket: str, photo_id: str, label: str) -> dict | None:
    p = uploads.get_photo(bucket, photo_id)
    if not p or not Path(p["path"]).exists():
        return None
    return {"ref": f"upload:{bucket}:{photo_id}", "path": p["path"], "kind": "photo", "label": label,
            "url": photo_url(bucket, photo_id)}


def candidates(post: dict, business_id: str) -> list[dict]:
    """Every picture a reel for this post may use, real photos first:
    {"ref", "path", "kind": "photo" | "design", "label", "url"}. A ref is only ever honoured
    if it is in this list, so a request can't reach another business's files."""
    creative = post.get("creative") or {}
    found: list[dict] = []
    for ref in creative.get("photo_refs") or []:            # a New post's own photos
        kind, _, rest = ref.partition(":")
        bucket, _, photo_id = rest.partition(":")
        if kind == "upload" and own_bucket_ok(bucket, business_id):
            c = _upload(bucket, photo_id, "Your photo")
            if c:
                found.append(c)
    for p in uploads.list_photos(post["campaign_id"]):
        c = _upload(post["campaign_id"], p["id"], "Campaign photo")
        if c:
            found.append(c)
    for a in brand.photos_of(business_id, ("locality", "office", "team")):
        if a.get("path") and Path(a["path"]).exists():
            found.append({"ref": f"brand:{a['id']}", "path": a["path"], "kind": "photo",
                          "label": {"locality": "Local photo", "office": "Office photo", "team": "Team photo"}.get(a.get("kind"), "Your photo"),
                          "url": f"/api/brand/assets/{a['id']}/file"})
    # A New post's picture and album slides are 4:5 copies of its own photos, already listed
    # above; only a picture with the owner's headline on it is something new.
    own_copies = bool(creative.get("photo_refs"))
    if post.get("media_path") and Path(post["media_path"]).exists() and not (own_copies and creative.get("plain_photo")):
        found.append({"ref": "post", "path": post["media_path"], "kind": "design",
                      "label": "This post's picture", "url": f"/media/{post['id']}.jpg"})
    for n, s in enumerate([] if own_copies else creative.get("slide_media") or [], start=1):
        if s.get("path") and Path(s["path"]).exists():
            found.append({"ref": f"slide:{n}", "path": s["path"], "kind": "design", "label": f"Slide {n + 1}",
                          "url": f"/media/{post['id']}/slides/{n}.jpg"})
    seen, out = set(), []
    for c in found:
        if c["ref"] not in seen and c["path"] not in seen:
            seen.update((c["ref"], c["path"]))
            out.append(c)
    return out


def photos_for(post: dict, business_id: str) -> list[Path]:
    """The photos a reel uses when nobody picks: the first few candidates."""
    return [Path(c["path"]) for c in candidates(post, business_id)[:DEFAULT_SCENES]]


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


def _end_line(profile: dict, cta: str = "") -> str:
    contact = profile.get("phone") or profile.get("instagram_handle") or ""
    cta = cta or "Message us to book"
    return f"{cta} · {contact}" if contact else cta


def _post_text(post: dict) -> str:
    spec = post.get("creative") or {}
    parts = [post.get("image_headline") or "", *(spec.get("key_points") or []),
             post.get("instagram_caption") or "", post.get("facebook_post") or ""]
    return "\n".join(p for p in parts if p)


def start_reel(store, post: dict, business_id: str, profile: dict, *, captions: list[str] | None = None,
               end_line: str | None = None, publish_as: str = "reel", photos: list[str] | None = None,
               ai: bool = False, music_id: str | None = None) -> dict:
    """Start making a reel for `post` in the background. Returns the post as it is now.

    `photos`: refs from `candidates`, in the order the owner wants (else the first few, or
    the director's choice). `captions`: one per chosen photo, used when `ai` is off.
    `ai`: let the director choose and order the photos (when none were picked), place the
    camera, and write the words."""
    pool = candidates(post, business_id)
    by_ref = {c["ref"]: c for c in pool}
    if photos:
        unknown = [r for r in photos if r not in by_ref]
        if unknown:
            raise ValueError("Some of those photos aren't available any more. Pick again.")
        chosen = [by_ref[r] for r in dict.fromkeys(photos)][:MAX_PHOTOS]
    else:
        chosen = pool[:reel_director.MAX_LOOK if ai else DEFAULT_SCENES]
    if not chosen:
        raise ValueError("Add a photo or two first (on the campaign or in Settings > Business), "
                         "or upload a finished video instead.")
    track = None
    if music_id:
        track = music.get_track(business_id, music_id)
        if track is None:
            raise ValueError("That music track isn't there any more. Pick another, or none.")
    publish_as = publish_as if publish_as in ("reel", "story") else "reel"
    if captions is None:
        defaults = iter(default_captions(post))
        captions = [next(defaults, "") if c["kind"] == "photo" else "" for c in chosen]
    captions = [(c or "").strip()[:90] for c in captions]
    current = _set(store, post["id"], kind="reel", status="rendering", error=None, path=None, poster=None,
                   publish_as=publish_as, photos=len(chosen), photo_refs=[c["ref"] for c in chosen],
                   captions=captions, ai={"wanted": ai}, picked=bool(photos), fit=None, filled=None,
                   source=None, cover_at=None,
                   music={"id": track["id"], "name": track["name"]} if track else None)
    out = video_dir() / f"{post['id']}.mp4"
    autogen._background(_make, store, post["id"], chosen, captions, ai, not photos, end_line, publish_as,
                        track, business_id, profile, out, name=f"reel-{post['id']}")
    return current


def _make(store, post_id: str, chosen: list[dict], captions: list[str], ai: bool, ai_may_choose: bool,
          end_line: str | None, publish_as: str, track: dict | None, business_id: str, profile: dict,
          out: Path) -> None:
    try:
        post = store.get_post(post_id)
        direction = None
        if ai:
            from business.profile import profile_text
            direction = reel_director.direct(
                chosen, post_text=_post_text(post), business=profile_text(profile),
                source_text=(post.get("rationale") or ""), story=publish_as == "story",
                min_scenes=1 if not ai_may_choose else min(3, len(chosen)),
                max_scenes=DEFAULT_SCENES if ai_may_choose else len(chosen))
        if direction and direction.ran:
            if not ai_may_choose:
                # The owner picked these photos: keep every one, in their order; the director
                # only places the camera and writes the words.
                by_index = {s["index"]: s for s in direction.scenes}
                plan = [by_index.get(i, {"index": i, "focus": (0.5, 0.5), "move": "auto", "caption": ""})
                        for i in range(len(chosen))]
            else:
                plan = direction.scenes
            scenes = [video.Scene(photo=Path(chosen[s["index"]]["path"]), caption=s["caption"],
                                  fit=chosen[s["index"]]["kind"] == "design", focus=tuple(s["focus"]), move=s["move"])
                      for s in plan]
            used = [chosen[s["index"]] for s in plan]
            words = [s["caption"] for s in plan]
            line = end_line or _end_line(profile, direction.end_line)
        else:
            scenes = [video.Scene(photo=Path(c["path"]), caption=captions[i] if i < len(captions) else "",
                                  fit=c["kind"] == "design") for i, c in enumerate(chosen[:DEFAULT_SCENES if ai_may_choose else MAX_PHOTOS])]
            used = chosen[:len(scenes)]
            words = [s.caption for s in scenes]
            line = end_line or _end_line(profile)
        spec = video.ReelSpec(scenes=scenes, end_title=profile.get("name", ""), end_line=line,
                              style=brand.style_for(business_id, profile), size=REEL_SIZE, fps=REEL_FPS,
                              music=Path(track["path"]) if track else None)
        limit = STORY_MAX_SECONDS if publish_as == "story" else video.MAX_SECONDS
        if spec.duration > limit:
            spec.seconds_per_photo = 2.5
        meta = video.render(spec, out)
        ai_note = ({"wanted": True, **direction.summary()} if direction else {"wanted": False})
        _set(store, post_id, status="ready", path=meta["path"], poster=meta["poster"], duration=meta["duration"],
             photos=len(used), photo_refs=[c["ref"] for c in used], captions=words, end_line=line, ai=ai_note)
    except Exception as exc:
        log.exception("reel render failed for %s", post_id)
        _set(store, post_id, status="failed", error=str(exc)[:300])


def save_upload(store, post: dict, upload_path: Path, *, publish_as: str = "reel", fit: str = "fill") -> dict:
    """Process an uploaded video (already streamed to `upload_path`) in the background.
    `fit`: "fill" puts a landscape or square clip on a full 9:16 frame over a blur of
    itself; "original" keeps its shape (media/video.normalise_upload)."""
    out = video_dir() / f"{post['id']}.mp4"
    current = _set(store, post["id"], kind="upload", status="rendering", error=None, path=None, poster=None,
                   publish_as=publish_as if publish_as in ("reel", "story") else "reel",
                   fit=fit if fit in ("fill", "original") else "fill", cover_at=None, photos=None,
                   photo_refs=None, captions=None, ai=None, music=None)
    autogen._background(_normalise, store, post["id"], upload_path, out, fit, name=f"video-{post['id']}")
    return current


def _normalise(store, post_id: str, src: Path, out: Path, fit: str = "fill") -> None:
    try:
        meta = video.normalise_upload(src, out, fit=fit)
        _set(store, post_id, status="ready", path=meta["path"], poster=meta["poster"], duration=round(meta["duration"], 1),
             width=meta["width"], height=meta["height"], filled=meta["filled"], source=meta["source"])
    except Exception as exc:
        log.warning("uploaded video rejected for %s: %s", post_id, exc)
        _set(store, post_id, status="failed", error=str(exc)[:300])
    finally:
        try:
            src.unlink(missing_ok=True)
        except OSError:
            pass


COVER_CHOICES = 6


def _cover_dir() -> Path:
    return video_dir() / "covers"


def covers(post: dict) -> list[dict]:
    """A few frames from across the post's ready video to choose its cover from:
    [{"at": seconds, "path"}]. Made once per video and reused."""
    v = ready_video(post)
    if not v:
        return []
    seconds = float(v.get("duration") or 0)
    if seconds <= 0:
        return []
    stamp = int(Path(v["path"]).stat().st_mtime)
    out = []
    for i in range(COVER_CHOICES):
        at = round(0.3 + (seconds - 0.6) * i / (COVER_CHOICES - 1), 2)
        path = _cover_dir() / f"{post['id']}-{stamp}-{i}.jpg"
        if not path.exists():
            video.frame_at(Path(v["path"]), at, path)
        out.append({"at": at, "path": str(path)})
    return out


def set_cover(store, post: dict, at: float) -> dict:
    """Use the frame at `at` seconds as the video's cover (Instagram's thumbnail, and what the
    Reels grid shows)."""
    v = ready_video(post)
    if not v:
        raise ValueError("This post has no finished video yet.")
    at = min(max(0.0, float(at)), max(0.0, float(v.get("duration") or 0) - 0.1))
    poster = Path(v["path"]).with_suffix(".jpg")
    video.frame_at(Path(v["path"]), at, poster)
    return _set(store, post["id"], poster=str(poster), cover_at=round(at, 2))


def set_publish_as(store, post_id: str, publish_as: str) -> dict:
    if publish_as not in ("reel", "story"):
        raise ValueError("publish as 'reel' or 'story'")
    v = info(store.get_post(post_id)) or {}
    if publish_as == "story" and (v.get("duration") or 0) > STORY_MAX_SECONDS:
        raise ValueError(f"A Story can be up to {STORY_MAX_SECONDS} seconds and this video is "
                         f"{v['duration']:.0f}. Keep it as a reel, or make a shorter one.")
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
